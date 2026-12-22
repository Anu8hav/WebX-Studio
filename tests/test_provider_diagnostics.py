import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from app.llm_router import HybridLLMRouter
from app.model import ModelServiceError
from app.schemas import ArchitectureContract
from app.settings import Settings


@pytest.mark.parametrize('body,stage', [('private-not-json', 'invalid_json'), ('{"private-secret":123}', 'schema_validation')])
def test_complete_schema_and_sanitized_failure(body, stage):
    router = HybridLLMRouter(Settings(agent_model_provider='gemini',gemini_api_key='offline',
        gemini_coding_model='gemini-helium',gemini_fallback_model='gemini-helium',gemini_min_gap_sec=0))
    router._post_gemini = AsyncMock(return_value=httpx.Response(200,json={
        'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':body}]}}]}))
    hook=AsyncMock()
    with pytest.raises(ModelServiceError,match=stage):
        asyncio.run(router.invoke_gemini_with_resilience('architecture','rules','private-context',ArchitectureContract,hook))
    assert router._post_gemini.await_count==2
    schema=json.dumps(ArchitectureContract.model_json_schema(),ensure_ascii=True)
    assert len(schema)>2500
    assert all(schema in c.args[2] for c in router._post_gemini.await_args_list)
    diagnostics=str(hook.await_args_list)
    assert stage in diagnostics
    assert 'private-secret' not in diagnostics and 'private-context' not in diagnostics and 'private-not-json' not in diagnostics


@pytest.mark.parametrize('role', ['supervisor','architecture','code_generation','testing','debugging','code_quality'])
def test_each_agent_validates_its_actual_schema(role):
    from app.demo import DemoFixtureModel
    from app.schemas import SupervisorOutput, BatchFileBundle, TestAgentOutput, QualityReview
    schema={'supervisor':SupervisorOutput,'architecture':ArchitectureContract,
            'code_generation':BatchFileBundle,'testing':TestAgentOutput,
            'debugging':BatchFileBundle,'code_quality':QualityReview}[role]
    fixture=asyncio.run(DemoFixtureModel().generate(role,'','{"batch":{"paths":["README.md"]}}',schema))
    router=HybridLLMRouter(Settings(agent_model_provider='gemini',gemini_api_key='offline',gemini_min_gap_sec=0))
    router._post_gemini=AsyncMock(return_value=httpx.Response(200,json={'candidates':[{
        'finishReason':'STOP','content':{'parts':[{'text':fixture.model_dump_json()}]}}]}))
    result=asyncio.run(router.invoke_gemini_with_resilience(role,'rules','test context',schema))
    assert isinstance(result,schema)
    assert router.last_call_meta['role']==role
    assert router._post_gemini.await_count==1
