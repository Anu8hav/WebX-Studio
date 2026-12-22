# Azure Foundry agent provider

Implementation ready; activation awaits private Azure configuration and explicit
AI-only rebuild authorization. No live provider request or container restart was made.

Current runtime: `AGENT_MODEL_PROVIDER=gemini` routes all six agents to
`gemini-helium`. Azure remains an inactive backup. The AI-only container was later
rebuilt for Gemini mode after both stores showed zero active runs; health passed.
Other service container IDs and the AI state volume were preserved. No inference
was initiated. See [temporary Gemini configuration](GEMINI_AGENT_PROVIDER.md).

## Private configuration

Edit `D:\projects\Webx-Studio\.env.mvp.ai` locally. Keep all existing Gemini,
Workspace, Build, persistence and service-auth settings. Add or update:

```dotenv
AGENT_MODEL_PROVIDER=azure_foundry
AZURE_OPENAI_ENDPOINT=https://YOUR-RESOURCE.openai.azure.com
AZURE_OPENAI_DEPLOYMENT=YOUR-GPT-4.1-MINI-DEPLOYMENT-NAME
AZURE_OPENAI_API_KEY=SET-PRIVATELY-IN-THIS-IGNORED-FILE
AZURE_OPENAI_MAX_OUTPUT_TOKENS=8192
```

The deployment must already point to **GPT-4.1-mini**. The deployment name need not
equal the model name. The adapter accepts Azure resource roots ending in
`.openai.azure.com` or `.services.ai.azure.com`, optionally with `/openai/v1`.
Do not supply a portal URL, project endpoint, deployment-specific URL or query string.
The v1 API requires no dated `api-version` setting.

The API key belongs only in the ignored AI environment file/secret delivery. Do not
paste it into chat, shell command arguments, source files or frontend variables.
Local execution outside Compose instead reads the same variables from AI_Web's
ignored `.env`. Azure values are currently absent from both known environment files.

This uses the documented [Azure OpenAI-compatible v1 Chat Completions API](https://learn.microsoft.com/en-us/rest/api/microsoft-foundry/azureopenai/chat)
with the `api-key` header, JSON mode, and local Pydantic schema validation.

## Routing and retained behavior

- Azure: Supervisor, Architect, Testing, Debugger (both bounded repair attempts),
  Code Quality.
- Gemini: primary Coder and existing Gemini model fallback chain. The existing
  last-resort coder fallback uses the selected agent model after Gemini exhaustion.
- All six graph nodes, human approval gates, remote Workspace persistence,
  delegation and Daytona Build adapter remain intact.
- Qwen remains available via `AGENT_MODEL_PROVIDER=qwen`, with
  `QWEN_PROVIDER=ollama` or `huggingface_gradio`. Unused HF credentials are not required
  when Azure is selected.
- Azure HTTP retries: at most three attempts for 429/500/502/503/504 per schema
  attempt; at most two schema attempts. Authentication errors fail immediately.
  Timeout/transport failures are sanitized. Incomplete/filtered output is rejected.

## Rebuild after authorization

Ensure no active AI task needs the current process before recreating AI. Do not
reactivate cancelled/failed runs. Run from PowerShell:

```powershell
Set-Location D:\projects\Webx-Studio
docker compose build ai
docker compose up -d --no-deps ai
docker compose ps ai
docker compose exec -T ai python -c "import httpx; r=httpx.get('http://127.0.0.1:8001/health',timeout=10); r.raise_for_status(); d=r.json(); print(d['status'],d['model_mode'])"
```

Health should report `ok hybrid_azure_foundry`. This does not invoke inference or
prove that the Azure key/deployment can serve requests. No PostgreSQL, Workspace,
Build or frontend container is rebuilt/recreated. AI storage remains mounted.
Do not use `docker compose down` or delete volumes.

## Focused verification

**25 passed** in 1.99 seconds. External HTTP transports blocked by test fixtures;
mocked transports used for provider responses. Covers all five Azure role calls,
output schema repair, preserved original context, token-limit/filter rejection,
sanitized auth/quota/overload/timeout errors, bounded retries, Azure endpoint and
secret validation, retained Gemini Coder, second Debugger attempt staying on Azure,
Qwen compatibility, and one authenticated dispatch/candidate integration flow.

Changed AI files: `app/model.py`, `app/settings.py`, `app/graph.py`, `.env.example`,
`tests/test_azure_provider.py`. No new dependency or changes to frontend, DB or Build.

Repeat from AI_Web:

```powershell
.venv/Scripts/python.exe -m pytest -q tests/test_azure_provider.py tests/test_hosted_model.py tests/test_final_integration.py::test_dispatch_plan_candidate_and_completed_recovery
```
