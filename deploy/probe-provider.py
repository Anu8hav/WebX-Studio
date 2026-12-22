"""One authorized provider request, no retries or fallback; emits no prompts or output."""
import asyncio
import json
import time
import httpx
from pydantic import ValidationError
from app.llm_router import HybridLLMRouter, _extract_gemini_text
from app.schemas import SupervisorOutput
from app.settings import Settings

async def main():
    router=HybridLLMRouter(Settings())
    started=time.monotonic()
    try:
        response=await router._post_gemini(router.gemini_coding_model,
            'Return only JSON matching the supplied schema.',
            'Summarize a tiny Vue/FastAPI notes application. Schema: '+json.dumps(SupervisorOutput.model_json_schema()),
            60, 'supervisor')
    except httpx.HTTPError as exc:
        print(json.dumps(dict(provider='gemini',model=router.gemini_coding_model,stage=type(exc).__name__,duration=round(time.monotonic()-started,2))))
        return
    evidence=dict(provider='gemini',requested_model=router.gemini_coding_model,http_status=response.status_code,duration=round(time.monotonic()-started,2))
    if response.status_code!=200:
        evidence['stage']='provider_http_error'
        try:
            error=response.json().get('error',{})
            status=error.get('status','')
            evidence['provider_status']=status if status in ('RESOURCE_EXHAUSTED','UNAUTHENTICATED','PERMISSION_DENIED','NOT_FOUND','INVALID_ARGUMENT','UNAVAILABLE','INTERNAL') else 'unknown'
        except ValueError:
            pass
    else:
        try:
            payload=response.json()
            version=payload.get('modelVersion','')
            evidence['reported_model']=version if isinstance(version,str) and version.replace('-','').replace('.','').isalnum() else 'unreported'
            SupervisorOutput.model_validate(json.loads(_extract_gemini_text(payload)))
            evidence['stage']='validated'
        except ValidationError:
            evidence['stage']='schema_validation'
        except ValueError:
            evidence['stage']='invalid_json'
        except RuntimeError:
            evidence['stage']='incomplete_output'
    print(json.dumps(evidence))

asyncio.run(main())
