import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.adapters.build_provider import HttpBuildServiceClient
from app.adapters.models import BuildProviderError, BuildRequest, CandidateSnapshotPayload, PersistenceError
from app.adapters.persistence import RemoteWorkspaceClient, active_remote_run
from app.settings import Settings


def test_build_timeout_and_required_token(monkeypatch):
    monkeypatch.delenv("BUILD_SERVICE_READ_TIMEOUT_SECONDS", raising=False)
    config = Settings(build_provider="http", internal_service_token="test-key")
    config.validate()
    client = HttpBuildServiceClient(config)
    assert client.timeout.read == 1080
    assert client.timeout.connect == config.http_connect_timeout_seconds
    assert RemoteWorkspaceClient(config).timeout.read == config.http_read_timeout_seconds
    monkeypatch.setenv("BUILD_SERVICE_READ_TIMEOUT_SECONDS", "1200")
    assert HttpBuildServiceClient(Settings(internal_service_token="x")).timeout.read == 1200
    for secret in ("", "   "):
        with pytest.raises(RuntimeError, match="INTERNAL_SERVICE_TOKEN"):
            Settings(build_provider="http", internal_service_token=secret).validate()
        with pytest.raises(BuildProviderError, match="INTERNAL_SERVICE_TOKEN"):
            HttpBuildServiceClient(Settings(internal_service_token=secret))


def test_timed_out_build_is_not_retried():
    async def run():
        requests = []
        def handle(request):
            requests.append(request)
            assert request.headers["X-Internal-Service-Key"] == "test-key"
            raise httpx.ReadTimeout("test timeout", request=request)
        original = httpx.AsyncClient
        with patch("app.adapters.build_provider.httpx.AsyncClient", side_effect=lambda **kw: original(
                **kw, transport=httpx.MockTransport(handle))):
            client = HttpBuildServiceClient(Settings(internal_service_token="test-key"))
            with pytest.raises(BuildProviderError, match="timed out"):
                await client.verify_and_build(BuildRequest(project_id="p", run_id="r", revision_id="v", source_hash="h"))
        assert len(requests) == 1
    asyncio.run(run())


def test_graph_remote_approval_is_resumable_and_checks_workspace_receipt():
    from langgraph.checkpoint.memory import InMemorySaver
    from app.graph import build_graph, resume_graph
    from app.adapters.models import BuildResult, ProjectManifest
    from test_orchestration import _FakeModel

    async def run():
        sequence = []
        class Persistence:
            mode = "remote"
            approved = False
            async def get_project_manifest(self, *args):
                sequence.append("source")
                return ProjectManifest(project_id="p", revision_id="v", files=[], source_hash="")
            async def save_candidate_snapshot(self, payload):
                sequence.append("candidate")
                return "candidate-1"
            async def run_state(self, run_id, status, **binding):
                sequence.append(status)
                assert binding["candidate_id"] == "candidate-1"
                assert binding["source_hash"]
            async def approved_revision(self, run_id, candidate_id, source_hash):
                assert candidate_id == "candidate-1" and source_hash
                if not self.approved:
                    raise PersistenceError("Workspace approval required")
                return "committed-revision-1"
        class Build:
            mode = "http"
            async def verify_and_build(self, request):
                sequence.append("build")
                return BuildResult(build_id="b", provider="http", passed=True, profile="mock",
                                   runtime_build="passed", checks=[])
        persistence = Persistence()
        graph = build_graph(_FakeModel(), AsyncMock(), 0, InMemorySaver(),
                            build_provider=Build(), persistence=persistence)
        config = {"configurable": {"thread_id": "r"}}
        initial = {"run_id": "r", "project_id": "p", "base_revision": "v",
                   "prompt": "Build an accessible item manager", "repair_count": 0, "stack": "vue-fastapi-postgres"}
        await graph.ainvoke(initial, config=config)
        awaiting = await resume_graph(graph, "r", {"approved": True})
        assert awaiting["status"] == "awaiting_user_approval"
        assert awaiting["candidate_id"] == "candidate-1"
        assert sequence == ["source", "candidate", "build", "awaiting_user_approval"]
        with pytest.raises(PersistenceError, match="Workspace approval"):
            await resume_graph(graph, "r", {"approved": True})
        persistence.approved = True
        completed = await resume_graph(graph, "r", {"approved": True})
        assert completed["status"] == "approved"
        assert completed["committed_revision"] == "committed-revision-1"
        assert not any("token" in key or "grant" in key for key in completed)
    asyncio.run(run())


def test_remote_headers_renewal_binding_and_no_fallback():
    async def run():
        requests = []
        expiry = (datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()
        def handle(request):
            requests.append(request)
            assert request.headers["X-Internal-Service-Key"] == "test-key"
            path = request.url.path
            if path.endswith("/state"):
                return httpx.Response(200, json={"project_id": "p", "base_revision": "v", "status": "running"})
            if "/delegations/" in path:
                return httpx.Response(200, json={"token": "renewed" if path.endswith("renew") else "initial",
                    "refresh_token": "refresh", "expires_at": expiry, "run_id": "r", "project_id": "p", "base_revision": "v"})
            assert request.headers["X-Delegation"] in {"initial", "renewed"}
            if path.endswith("/candidates"):
                return httpx.Response(200, json={"candidate_id": "c"})
            return httpx.Response(200, json={"project_id": "p", "revision_id": "v", "files": [], "source_hash": ""})
        original = httpx.AsyncClient
        client = RemoteWorkspaceClient(Settings(internal_service_token="test-key"))
        with patch("app.adapters.persistence.httpx.AsyncClient", side_effect=lambda **kw: original(
                **kw, transport=httpx.MockTransport(handle))):
            with pytest.raises(PersistenceError, match="assignment"):
                await client.get_project_manifest("p", "v")
            await client.bind_run("r", "p", "v", "assignment-proof")
            token = active_remote_run.set("r")
            try:
                await client.get_project_manifest("p", "v")
                client._credentials["r"]["expires"] = 0
                await client.get_project_manifest("p", "v")
                await client.run_state("r", "running")
                assert "token" not in client._credentials["r"]
                assert "refresh" not in client._credentials["r"]
                await client.get_project_manifest("p", "v")
                candidate = CandidateSnapshotPayload(project_id="p", run_id="r", base_revision="v",
                                                      files=[{"path": "README.md", "content": "ok"}], source_hash="h")
                assert await client.save_candidate_snapshot(candidate) == "c"
                with pytest.raises(PersistenceError):
                    await client.get_project_manifest("other", "v")
                with pytest.raises(PersistenceError, match="authenticated user"):
                    await client.commit_revision(None)
                client._credentials["r"]["expires"] = 0
                with patch.object(client, "_request", AsyncMock(side_effect=PersistenceError("renew denied"))):
                    with pytest.raises(PersistenceError, match="renew denied"):
                        await client._delegation("r")
            finally:
                active_remote_run.reset(token)
        assert sum(r.url.path.endswith("/renew") for r in requests) == 1
        assert not any(r.method == "PATCH" for r in requests)
    asyncio.run(run())


def test_internal_approval_callback_requires_actual_user_receipt(tmp_path):
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from app.main import create_app
    from test_orchestration import _FakeModel
    config = Settings(persistence_mode="remote", internal_service_token="service-key", api_key="api-key",
                      enable_local_preview_runner=False, state_dir=tmp_path / "state",
                      checkpoints_dir=tmp_path / "checkpoints", langsmith_tracing=False)
    app = create_app(config, model=_FakeModel())
    run_id = str(uuid4())
    with TestClient(app) as client:
        runtime = app.state.runtime
        state = {"run_id": run_id, "project_id": "p", "base_revision": "v", "candidate_id": "c",
                 "source_hash": "h", "status": "awaiting_user_approval"}
        runtime["store"].create_run(run_id, "p", "v", {}, state, "p0-test-key")
        runtime["store"].update_run(run_id, "awaiting_plan", state)
        plan = client.post(f"/v1/runs/{run_id}/plan-approval", headers={"X-API-Key": "api-key"}, json={"approved": True})
        assert plan.status_code == 409
        assert runtime["store"].get_run(run_id)["status"] == "awaiting_plan"
        runtime["store"].update_run(run_id, "awaiting_user_approval", state)
        url = f"/internal/runs/{run_id}/approval"
        assert client.post(url).status_code == 401
        assert client.post(url, headers={"X-Internal-Service-Key": "wrong"}).status_code == 401
        service = {"X-Internal-Service-Key": "service-key"}
        assert client.post(url, headers=service).status_code == 409
        assert client.post("/v1/runs", headers={"X-API-Key": "api-key", "Idempotency-Key": "p0-run-key"}, json={
            "project_id": "p", "base_revision": "v", "prompt": "Build an item manager"}).status_code == 403
        persistence = runtime["persistence"]
        persistence._credentials[run_id] = {"proof": "in-memory-proof", "project_id": "p", "base_revision": "v"}
        receipt = {"approvals": [{"candidate_id": "c", "source_hash": "h", "base_revision": "v", "revision_id": "new"}]}
        with patch.object(persistence, "run_state", AsyncMock(return_value=receipt)):
            runtime["graph"] = type("Graph", (), {"ainvoke": AsyncMock(return_value=state | {"status": "approved"})})()
            assert client.post(url, headers=service).status_code == 202
            assert client.post(url, headers=service).status_code == 202
            result = client.get(f"/v1/runs/{run_id}", headers={"X-API-Key": "api-key"})
            assert result.json()["status"] == "approved"
        assert run_id not in persistence._credentials
