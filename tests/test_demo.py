import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.demo import DEMO_PREFIX, DemoFixtureModel, fixture_files
from app.graph import _invoke_with_progress
from app.schemas import ArchitectureContract, SupervisorOutput
from app.verification import verify_candidate


def test_demo_fixture_passes_real_static_validation():
    plan = asyncio.run(DemoFixtureModel().generate('architecture', '', '{}', ArchitectureContract))
    files = [dict(path=k, content=v) for k,v in fixture_files().items()]
    checks = verify_candidate(files, plan.acceptance_checks)
    assert checks['passed'], [c for c in checks['checks'] if not c['passed']]
    assert 'DEMO MODE' in plan.summary


def test_fixture_is_explicit_and_live_path_unchanged():
    model = AsyncMock()
    model.generate.return_value = SupervisorOutput(summary='A live mocked response')
    callback = AsyncMock()
    state = dict(run_id='test', prompt=DEMO_PREFIX + 'QuickNotes fixture')
    result = asyncio.run(_invoke_with_progress(model,callback,state,'supervisor','planning','working','supervisor','','',SupervisorOutput))
    assert 'DEMO MODE' in result.summary
    model.generate.assert_not_called()
    state['prompt'] = 'An ordinary live brief'
    # Plain model protocol without optional hybrid methods.
    class Plain:
        generate = model.generate
    result = asyncio.run(_invoke_with_progress(Plain(),callback,state,'supervisor','planning','working','supervisor','','',SupervisorOutput))
    assert result.summary == 'A live mocked response'
    model.generate.assert_awaited_once()


def test_demo_retains_plan_candidate_and_user_receipt_gates(tmp_path):
    from test_final_integration import settings, control, wait_until, HEADERS, RESULT
    from app.main import create_app
    from app.adapters.models import ProjectManifest, BuildResult

    class NeverInfer:
        async def generate(self, *args, **kwargs):
            raise AssertionError('Demo must never infer')

    rid, project, base, candidate = [str(uuid4()) for _ in range(4)]
    binding = dict(project_id=project, base_revision=base)
    app = create_app(settings(tmp_path), model=NeverInfer())
    path = '/internal/runs/' + rid
    with TestClient(app, headers=HEADERS) as api:
        rt=app.state.runtime
        p=rt['persistence']
        p._request=AsyncMock(return_value=dict(binding,status='running',approvals=[]))
        p.get_project_manifest=AsyncMock(return_value=ProjectManifest(project_id=project,revision_id=base,files=[]))
        p.save_candidate_snapshot=AsyncMock(return_value=candidate)
        build=rt['build_provider'].verify_and_build=AsyncMock(return_value=BuildResult(**RESULT))
        assert api.post('/internal/runs',json=dict(binding,run_id=rid,run_authorization_grant='test-assignment-proof',prompt=DEMO_PREFIX+'QuickNotes fixed demo fixture')).status_code==202
        wait_until(lambda: rid not in rt['tasks'])
        assert rt['store'].get_run(rid)['status']=='awaiting_plan'
        build.assert_not_called()
        view=api.post(path+'/view',json=binding).json()
        command=control(rid,binding,'plan_approval',dict(approved=True,revise=False,expected_plan_hash=view['plan_hash']))
        p.verify_command=AsyncMock(return_value=command)
        assert api.post(path+'/commands',json={'command_id':command['command_id']}).status_code==202
        wait_until(lambda: rid not in rt['tasks'])
        assert rt['store'].get_run(rid)['status']=='awaiting_user_approval'
        assert rt['store'].get_run(rid)['state']['candidate_id']==candidate
        build.assert_awaited_once()
        p.save_candidate_snapshot.assert_awaited_once()
        assert api.post(path+'/approval').status_code==409
        assert rt['store'].get_run(rid)['status']=='awaiting_user_approval'
