import asyncio
import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.graph import _invoke_with_progress
from app.llm_router import HybridLLMRouter
from app.main import create_app
from app.model import ModelServiceError
from app.schemas import SupervisorOutput
from app.settings import Settings


def config(**values):
    return Settings(**dict(dict(agent_model_provider='gemini', gemini_api_key='offline-test-only',
        gemini_coding_model='gemini-helium', gemini_fallback_model='gemini-helium',
        gemini_min_gap_sec=0, qwen_provider='huggingface_gradio', hf_token=''), **values))


@pytest.mark.parametrize('role', ['supervisor', 'architecture', 'code_generation', 'testing', 'debugging', 'code_quality'])
def test_all_six_roles_use_gemini_without_initializing_qwen(role):
    with patch('app.llm_router.create_model', side_effect=AssertionError('No backup initialization')):
        router = HybridLLMRouter(config())
    router._post_gemini = AsyncMock(return_value=httpx.Response(200, json={'candidates': [{
        'finishReason': 'STOP', 'content': {'parts': [{'text': json.dumps({'summary': 'Valid structured response.'})}]}}]}))
    progress = AsyncMock()
    result = asyncio.run(_invoke_with_progress(router, progress, {'run_id': 'offline'},
        role, 'planning', 'Working', role, 'rules', 'context', SupervisorOutput,
        use_coding_llm=role == 'code_generation'))
    assert result.summary == 'Valid structured response.'
    assert router._post_gemini.await_args.args[0] == 'gemini-helium'
    assert router.local_model is None
    assert router.mode == 'gemini' and router.model_name == 'gemini-helium'
    assert any(call.args[-1] == {'router_event': 'REQUEST'} for call in progress.await_args_list)


def test_failure_is_bounded_without_hf_or_azure_fallback(monkeypatch):
    router = HybridLLMRouter(config())
    router._post_gemini = AsyncMock(side_effect=httpx.ReadTimeout('private response'))
    monkeypatch.setattr(asyncio, 'sleep', AsyncMock())
    with pytest.raises(ModelServiceError, match='non-Gemini fallback disabled'):
        asyncio.run(router.invoke_local('architecture', 'rules', 'data', SupervisorOutput))
    assert router._post_gemini.await_count == 3
    assert {call.args[0] for call in router._post_gemini.await_args_list} == {'gemini-helium'}
    assert router.local_model is None


def test_missing_key_fails_closed():
    cfg = config(gemini_api_key='')
    with pytest.raises(RuntimeError, match='GEMINI_API_KEY'):
        cfg.validate()
    with pytest.raises(ModelServiceError, match='fallback disabled'):
        asyncio.run(HybridLLMRouter(cfg).invoke_local('supervisor', 'rules', 'data', SupervisorOutput))


def test_health_does_not_invoke_provider(tmp_path):
    cfg = config(state_dir=tmp_path, checkpoints_dir=tmp_path/'checkpoints',
                 enable_local_preview_runner=False, langsmith_tracing=False)
    with patch('app.llm_router.create_model', side_effect=AssertionError('No HF/Azure initialization')):
        with TestClient(create_app(cfg)) as api:
            data = api.get('/health').json()
            assert data['status'] == 'ok'
            assert data['model_mode'] == 'gemini'
            assert data['model_name'] == 'gemini-helium'
