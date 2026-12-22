import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.checkpoints import BatchCheckpointStore
from app.graph import (_completed_file_paths, _generation_context,
                       _resolve_generation_batches, _validate_batch_files)
from app.integration_commands import routes
from app.llm_router import HybridLLMRouter, _extract_gemini_text
from app.model import ModelServiceError
from app.schemas import BatchFileBundle
from app.settings import Settings


class Result(BaseModel):
    value: str


def router():
    return HybridLLMRouter(Settings(gemini_api_key='test-only', gemini_min_gap_sec=0),
                           local_model=SimpleNamespace(model_name='mock'))


def test_split_compact_context_and_complete_paths():
    plan = dict(title='Cafe', entities=[{'name': 'Reservation'}], api_operations=['POST /reservations'],
                acceptance_checks=['Keyboard access'], design_direction={'palette': 'warm'},
                batches=[dict(id='large', paths=['frontend/src/App.vue', 'frontend/src/Home.vue'])])
    batches = _resolve_generation_batches(plan)
    assert all(len(b['paths']) == 1 for b in batches)
    assert len({b['id'] for b in batches}) == len(batches) == 3
    context = json.loads(_generation_context(dict(plan=plan, prompt='Build cafe'), batches[0],
        {'region': 'global', 'duplicated': 'x' * 10000}, 'Accessibility rules', {}, ''))
    assert context['contract'] == {k: v for k, v in plan.items() if k != 'batches'}
    assert context['compliance_profile'] == {'region': 'global'}
    assert len(json.dumps(context)) < 2000
    bundle = BatchFileBundle(files=[dict(path='frontend/src/App.vue', content='complete')])
    assert _validate_batch_files(bundle, batches[0])[0]['content'] == 'complete'
    with pytest.raises(ValueError, match='batch paths'):
        _validate_batch_files(bundle, batches[1])


def test_checkpoints_preserve_outputs_and_legacy_completion(tmp_path):
    store = BatchCheckpointStore(tmp_path)
    store.initialize_if_missing('run', 'prompt', {}, {}, [{'id': 'legacy'}])
    store.record_batch('run', 'legacy', [dict(path='README.md', content='keep exactly')], {})
    store.mark_status('run', 'paused', 'ReadTimeout')
    saved = store.initialize_if_missing('run', 'prompt', {}, {}, [])
    assert saved['files'] == {'README.md': 'keep exactly'}
    assert _completed_file_paths(saved) == {'README.md'}
    assert store.load('other-run') is None


def test_output_limit_rejects_even_parseable_partial_response():
    with pytest.raises(ModelServiceError, match='incomplete batch discarded'):
        _extract_gemini_text({'candidates': [dict(finishReason='MAX_TOKENS',
            content={'parts': [{'text': '{"value":"looks valid"}'}]})]})


def test_request_uses_configured_model_and_output_budget(monkeypatch):
    r = router()
    captured = []
    client = httpx.AsyncClient
    def handle(request):
        captured.append(request)
        return httpx.Response(200, json={'candidates': []})
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw:
        client(transport=httpx.MockTransport(handle), **kw))
    asyncio.run(r._post_gemini('configured-model', 'instructions', 'context', 180))
    assert captured[0].url.path.endswith('/configured-model:generateContent')
    assert json.loads(captured[0].content)['generationConfig']['maxOutputTokens'] == 8192
    monkeypatch.setenv('GEMINI_CODING_MODEL', 'another-model')
    monkeypatch.setenv('GEMINI_MAX_OUTPUT_TOKENS', '4096')
    assert Settings().gemini_coding_model == 'another-model'
    assert Settings().gemini_max_output_tokens == 4096
    with pytest.raises(RuntimeError, match='GEMINI_MAX_OUTPUT_TOKENS'):
        Settings(gemini_max_output_tokens=0).validate()


@pytest.mark.parametrize('failure', ['timeout', 401, 429, 503])
def test_bounded_retries_and_sanitized_provider_outcomes(monkeypatch, failure):
    r = router()
    if failure == 'timeout':
        r._post_gemini = AsyncMock(side_effect=httpx.ReadTimeout('secret-response-body'))
    else:
        r._post_gemini = AsyncMock(return_value=httpx.Response(failure, text='secret-response-body'))
    monkeypatch.setattr(asyncio, 'sleep', AsyncMock())
    hook = AsyncMock()
    with pytest.raises(RuntimeError):
        asyncio.run(r._invoke_single_gemini_model('mock', 'code_generation', 'instructions', 'context', Result, hook))
    assert r._post_gemini.await_count == (1 if failure == 401 else 3)
    logs = str(hook.call_args_list)
    assert 'secret-response-body' not in logs
    assert 'duration_seconds=' in logs
    assert ('ReadTimeout' if failure == 'timeout' else f'http_status={failure}') in logs


@pytest.mark.parametrize('durable', [False, True])
def test_plan_ack_requires_durable_id_but_not_generation_completion(durable):
    rid, cid, project, base = [str(uuid4()) for _ in range(4)]
    row = dict(command_id=cid, run_id=rid, project_id=project, base_revision=base,
               kind='plan_approval', status='pending', cleanup_status='pending', error_code=None)
    def update(command_id, status):
        assert command_id == cid
        row['status'] = status
    graph = SimpleNamespace(aget_state=AsyncMock(return_value=SimpleNamespace(values={
        'plan_command_id': cid if durable else 'not-applied', 'status': 'generating'})))
    runtime = {'store': SimpleNamespace(command=lambda _: row, command_status=update), 'graph': graph}
    app = FastAPI()
    async def key():
        return None
    launch, execute = AsyncMock(), AsyncMock()
    app.include_router(routes(runtime, key, launch, execute))
    with TestClient(app) as api:
        result = api.post(f'/internal/runs/{rid}/commands/{cid}/status',
                          json=dict(project_id=project, base_revision=base))
    assert result.status_code == 200
    assert result.json()['status'] == ('applied' if durable else 'pending')
    launch.assert_not_called()
    execute.assert_not_called()


def test_generation_failure_does_not_revoke_durable_plan_application(tmp_path):
    from app.main import create_app
    from app.adapters.models import ProjectManifest
    from test_final_integration import settings, control, wait_until, HEADERS
    from test_orchestration import _FakeModel

    class FailedGenerator(_FakeModel):
        async def generate(self, role, instructions, context, schema):
            if schema is BatchFileBundle:
                raise RuntimeError("Mock generation failure")
            return await super().generate(role, instructions, context, schema)

    rid, project, base = [str(uuid4()) for _ in range(3)]
    binding = dict(project_id=project, base_revision=base)
    app = create_app(settings(tmp_path), model=FailedGenerator())
    path = '/internal/runs/' + rid
    with TestClient(app, headers=HEADERS) as api:
        rt = app.state.runtime
        persistence = rt['persistence']
        persistence._request = AsyncMock(return_value=dict(binding, status='running', approvals=[]))
        persistence.get_project_manifest = AsyncMock(return_value=ProjectManifest(
            project_id=project, revision_id=base, files=[]))
        assert api.post('/internal/runs', json=dict(binding, run_id=rid,
            run_authorization_grant='test-assignment-proof', prompt='Create an item manager')).status_code == 202
        wait_until(lambda: rid not in rt['tasks'])
        view = api.post(path + '/view', json=binding).json()
        command = control(rid, binding, 'plan_approval', dict(approved=True, revise=False,
            expected_plan_hash=view['plan_hash']))
        persistence.verify_command = AsyncMock(return_value=command)
        assert api.post(path + '/commands', json={'command_id': command['command_id']}).status_code == 202
        wait_until(lambda: rid not in rt['tasks'])
        assert rt['store'].get_run(rid)['status'] == 'failed'
        assert rt['store'].command(command['command_id'])['status'] == 'applied'
