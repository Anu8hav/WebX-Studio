import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.llm_router import HybridLLMRouter
from app.model import AzureFoundryStructuredModel, ModelServiceError, create_model
from app.schemas import SupervisorOutput, CodeBundle
from app.settings import Settings


def config(**values):
    return Settings(**dict(dict(agent_model_provider='azure_foundry',
        azure_openai_endpoint='https://offline-test.openai.azure.com',
        azure_openai_deployment='my-gpt-4.1-mini', azure_openai_api_key='fake-azure-secret',
        gemini_api_key='fake-gemini-secret', gemini_min_gap_sec=0,
        qwen_provider='huggingface_gradio', hf_token=''), **values))


def wire(monkeypatch, replies):
    requests = []
    values = iter(replies)
    original = httpx.AsyncClient
    def handle(request):
        requests.append(request)
        result = next(values)
        if isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw:
        original(transport=httpx.MockTransport(handle), **kw))
    monkeypatch.setattr(asyncio, 'sleep', AsyncMock())
    return requests


def completion(text='{"summary":"A valid scoped request."}', reason='stop'):
    return httpx.Response(200, json={'choices': [{'finish_reason': reason,
        'message': {'content': text}}]})


@pytest.mark.parametrize('role', ['supervisor', 'architecture', 'testing', 'debugging', 'code_quality'])
def test_non_coding_roles_use_azure(monkeypatch, role):
    requests = wire(monkeypatch, [completion()])
    r = HybridLLMRouter(config())
    assert isinstance(r.local_model, AzureFoundryStructuredModel)
    result = asyncio.run(r.invoke_local(role, 'Instructions', 'Original architecture and revision feedback', SupervisorOutput))
    assert result.summary == 'A valid scoped request.'
    request = requests[0]
    assert str(request.url) == 'https://offline-test.openai.azure.com/openai/v1/chat/completions'
    assert request.headers['api-key'] == 'fake-azure-secret'
    body = json.loads(request.content)
    assert body['model'] == 'my-gpt-4.1-mini'
    assert body['response_format'] == {'type': 'json_object'}
    assert body['max_tokens'] == 8192
    assert 'Original architecture' in body['messages'][1]['content']
    assert r.last_call_meta['provider'] == 'azure_foundry'


def test_schema_repair_keeps_original_context(monkeypatch):
    requests = wire(monkeypatch, [completion('{}'), completion()])
    model = create_model(config())
    assert asyncio.run(model.generate('architecture', 'rules', 'original requirements', SupervisorOutput)).summary
    assert len(requests) == 2
    messages = json.loads(requests[-1].content)['messages']
    assert 'original requirements' in messages[1]['content']
    assert messages[-1]['role'] == 'user'


@pytest.mark.parametrize('reason', ['length', 'content_filter'])
def test_incomplete_output_is_not_accepted(monkeypatch, reason):
    requests = wire(monkeypatch, [completion(reason=reason)])
    with pytest.raises(ModelServiceError, match='discarded'):
        asyncio.run(create_model(config()).generate('architecture', 'rules', 'data', SupervisorOutput))
    assert len(requests) == 1


@pytest.mark.parametrize('status,attempts', [(401, 1), (429, 3), (503, 3)])
def test_http_errors_are_bounded_and_sanitized(monkeypatch, status, attempts):
    requests = wire(monkeypatch, [httpx.Response(status, text='secret-provider-body')] * attempts)
    with pytest.raises(ModelServiceError, match=f'HTTP {status}') as error:
        asyncio.run(create_model(config()).generate('supervisor', 'rules', 'data', SupervisorOutput))
    assert len(requests) == attempts
    assert 'secret-provider-body' not in str(error.value)


def test_read_timeout_is_sanitized(monkeypatch):
    wire(monkeypatch, [httpx.ReadTimeout('secret-provider-body')])
    with pytest.raises(ModelServiceError, match='ReadTimeout') as error:
        asyncio.run(create_model(config()).generate('supervisor', 'rules', 'data', SupervisorOutput))
    assert 'secret-provider-body' not in str(error.value)


def test_gemini_still_handles_coding():
    r = HybridLLMRouter(config())
    r.local_model.generate = AsyncMock(side_effect=AssertionError('Coder must use Gemini'))
    r._post_gemini = AsyncMock(return_value=httpx.Response(200, json={'candidates': [{
        'finishReason': 'STOP', 'content': {'parts': [{'text': json.dumps({
        'files': [{'path': 'README.md', 'content': 'complete'}], 'summary': 'Complete file'})}]}}]}))
    result = asyncio.run(r.invoke_gemini_with_resilience('code_generation', 'rules', 'data', CodeBundle))
    assert result.files[0].content == 'complete'
    r.local_model.generate.assert_not_called()
    r._post_gemini.assert_awaited_once()


def test_configuration_and_qwen_compatibility():
    assert 'fake-azure-secret' not in repr(config())
    assert create_model(config(azure_openai_endpoint='https://offline-test.services.ai.azure.com/openai/v1')).url.endswith('/openai/v1/chat/completions')
    with pytest.raises(RuntimeError, match='required'):
        create_model(config(azure_openai_api_key=''))
    with pytest.raises(RuntimeError, match='HTTPS resource'):
        create_model(config(azure_openai_endpoint='https://untrusted.example/openai/v1'))
    assert create_model(Settings(agent_model_provider='qwen', qwen_provider='ollama')).mode == 'ollama'
    assert create_model(Settings(agent_model_provider='qwen', qwen_provider='huggingface_gradio', hf_token='fake')).mode == 'huggingface_gradio'


def test_azure_debugger_second_attempt_does_not_escalate_to_gemini():
    from app.graph import build_graph
    r = HybridLLMRouter(config())
    r.invoke_local = AsyncMock(return_value=CodeBundle(files=[{'path': 'README.md', 'content': 'fixed'}], summary='Fixed file'))
    r.invoke_gemini_with_resilience = AsyncMock(side_effect=AssertionError('Debugger must remain on Azure'))
    graph = build_graph(r, AsyncMock(), 2, None)
    result = asyncio.run(graph.nodes['debugger'].bound.ainvoke(dict(
        run_id='test', prompt='Create a task manager', repair_count=1,
        candidate=[{'path': 'README.md', 'content': 'old'}], plan={},
        verification={'checks': [{'name': 'dependencies:README.md', 'passed': False}]},
        quality_review={})))
    assert result['repair_count'] == 2
    r.invoke_local.assert_awaited_once()
    r.invoke_gemini_with_resilience.assert_not_called()
