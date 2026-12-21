import asyncio
import threading
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.llm_router import HybridLLMRouter
from app.model import HuggingFaceGradioStructuredModel, ModelServiceError, create_model
from app.schemas import SupervisorOutput
from app.settings import Settings
from app.adapters.tracing import redact_text


class FakeClient:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.calls = []

    def predict(self, **kwargs):
        self.calls.append(kwargs)
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


class HostedModelTests(unittest.IsolatedAsyncioTestCase):
    def settings(self, **kwargs):
        return Settings(qwen_provider="huggingface_gradio", hf_token="private-test-token", **kwargs)

    async def test_request_and_schema(self):
        model = create_model(self.settings())
        client = FakeClient(['{"summary":"A scoped application.","clarifying_questions":[]}'])
        model._client = client
        result = await model.generate("supervisor", "instructions", "project", SupervisorOutput)
        self.assertEqual(result.summary, "A scoped application.")
        self.assertEqual(client.calls[0]["max_new_tokens"], 512)
        self.assertEqual(client.calls[0]["api_name"], "/generate")
        self.assertIn("project", client.calls[0]["prompt"])
        self.assertIn("summary", client.calls[0]["system_prompt"])

    async def test_client_constructor_arguments_and_reuse(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        client = FakeClient(['{"summary":"A scoped application."}'] * 2)
        ctor = MagicMock(return_value=client)
        with patch.dict("sys.modules", {"gradio_client": SimpleNamespace(Client=ctor)}):
            model = create_model(self.settings())
            for _ in range(2):
                await model.generate("supervisor", "sys", "data", SupervisorOutput)
        ctor.assert_called_once_with(
            "anu8hav/site-studio-qwen", token="private-test-token",
            max_workers=1, analytics_enabled=False,
        )

    async def test_malformed_truncated_and_schema_failure_have_bounded_repair(self):
        good = '{"summary":"A scoped application."}'
        for broken in ("not JSON", '{"summary":', '{"summary":"x"}'):
            model = create_model(self.settings())
            client = FakeClient([broken, good])
            model._client = client
            self.assertEqual((await model.generate("supervisor", "sys", "data", SupervisorOutput)).summary, "A scoped application.")
            self.assertEqual(len(client.calls), 2)
            self.assertIn("Previous output", client.calls[1]["prompt"])
        model = create_model(self.settings())
        client = FakeClient(["{}", "{}"])
        model._client = client
        with self.assertRaisesRegex(ModelServiceError, "invalid JSON/schema"):
            await model.generate("supervisor", "sys", "data", SupervisorOutput)
        self.assertEqual(len(client.calls), 2)

    async def test_failure_classification_and_retry_bound(self):
        for message, category, attempts in (
            ("401 unauthorized private-test-token", "authentication", 1),
            ("429 quota exceeded", "quota", 1),
            ("timed out", "timeout", 1),
            ("network disconnected", "transient network", 2),
        ):
            model = create_model(self.settings())
            client = FakeClient([RuntimeError(message)] * attempts)
            model._client = client
            with patch("app.model.asyncio.sleep", return_value=None):
                with self.assertRaisesRegex(ModelServiceError, category) as caught:
                    await model.generate("supervisor", "sys", "data", SupervisorOutput)
            self.assertNotIn("private-test-token", str(caught.exception))
            self.assertEqual(len(client.calls), attempts)

    async def test_cancel_does_not_release_slot_until_worker_finishes(self):
        entered = threading.Event()
        release = threading.Event()

        class BlockingClient:
            def predict(self, **kwargs):
                entered.set()
                release.wait(2)
                return '{"summary":"A scoped application."}'

        model = create_model(self.settings(hf_queue_timeout_seconds=0.05))
        model._client = BlockingClient()
        first = asyncio.create_task(model.generate("supervisor", "sys", "a", SupervisorOutput))
        self.assertTrue(await asyncio.to_thread(entered.wait, 1))
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        with self.assertRaisesRegex(ModelServiceError, "queue timeout"):
            await model.generate("supervisor", "sys", "b", SupervisorOutput)
        release.set()
        await asyncio.sleep(0.05)
        self.assertEqual((await model.generate("supervisor", "sys", "c", SupervisorOutput)).summary, "A scoped application.")

    async def test_request_timeout_keeps_slot_busy(self):
        entered = threading.Event()
        release = threading.Event()

        class BlockingClient:
            def predict(self, **kwargs):
                entered.set()
                release.wait(2)
                return '{"summary":"A scoped application."}'

        model = create_model(self.settings(hf_request_timeout_seconds=0.05, hf_queue_timeout_seconds=0.05))
        model._client = BlockingClient()
        try:
            with self.assertRaisesRegex(ModelServiceError, "request timeout"):
                await model.generate("supervisor", "sys", "a", SupervisorOutput)
            self.assertTrue(entered.is_set())
            with self.assertRaisesRegex(ModelServiceError, "queue timeout"):
                await model.generate("supervisor", "sys", "b", SupervisorOutput)
        finally:
            release.set()

    async def test_gemini_coding_route_uses_gemini(self):
        from app.schemas import BatchFileBundle
        from unittest.mock import AsyncMock

        settings = self.settings(gemini_api_key="test-gemini-key", gemini_min_gap_sec=0)
        router = HybridLLMRouter(settings)
        expected = BatchFileBundle.model_validate({
            "files": [{"path": "README.md", "content": "# Test"}], "summary": "Created file"
        })
        with patch.object(router, "_invoke_single_gemini_model", new=AsyncMock(return_value=expected)) as call:
            result = await router.invoke_gemini_with_resilience("code_generation", "sys", "data", BatchFileBundle)
        self.assertEqual(result, expected)
        call.assert_awaited_once()
        self.assertEqual(call.await_args.kwargs["model_id"], settings.gemini_coding_model)

    async def test_hosted_routing_and_startup_without_ollama(self):
        settings = self.settings(ollama_base_url="", gemini_api_key="")
        settings.validate()
        router = HybridLLMRouter(settings)
        self.assertEqual(router.mode, "huggingface_gradio")
        self.assertIsInstance(router.local_model, HuggingFaceGradioStructuredModel)
        router.local_model._client = FakeClient(['{"summary":"A scoped application."}'])
        await router.generate("supervisor", "sys", "data", SupervisorOutput)
        self.assertEqual(router.last_call_meta["provider"], "huggingface_gradio")
        self.assertIn("[REDACTED_SECRET]", redact_text("HF_TOKEN=private-test-token"))


class HostedStartupTests(unittest.TestCase):
    def test_api_starts_in_hosted_mode_without_ollama(self):
        from fastapi.testclient import TestClient
        from app.main import create_app

        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(qwen_provider="huggingface_gradio", hf_token="private-test-token", ollama_base_url="", state_dir=Path(directory), enable_local_preview_runner=False)
            with TestClient(create_app(settings)) as client:
                health = client.get("/health")
                self.assertEqual(health.status_code, 200)
                self.assertIn("huggingface_gradio", health.json()["model_mode"])


if __name__ == "__main__":
    unittest.main()
