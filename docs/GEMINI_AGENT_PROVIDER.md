# Temporary Gemini-only agents

Active configuration in ignored `.env.mvp.ai`:

```dotenv
AGENT_MODEL_PROVIDER=gemini
GEMINI_CODING_MODEL=gemini-helium
GEMINI_FALLBACK_MODEL=gemini-helium
```

Existing Gemini API key is unchanged and was not printed. All six graph agents
use the existing Gemini adapter. Setting both model names identically avoids a
second-model fallback. Gemini-only mode does not initialize Qwen, Hugging Face or
Azure and fails closed after bounded Gemini retries; it never falls back to them.
Azure/Qwen implementations and configuration remain available as inactive backups.
One-file generation, output validation, user approvals, delegation, remote Workspace
persistence and Daytona Build integration remain intact.

Focused offline verification: **21 passed**. External HTTP transport blocked.
Tests cover all six role routes, request-event reporting, bounded exhaustion,
no fallback, missing-key rejection, health without inference, generation reliability
and inactive Azure/Qwen compatibility.

Before recreation: zero active Workspace runs and zero nonterminal AI runs.
Executed only `docker compose build ai` and `docker compose up -d --no-deps ai`.
Health: `ok`, mode `gemini`, model `gemini-helium`, persistence `remote`, Build `http`.
PostgreSQL, Workspace, Build and frontend retained identical container IDs.
No live inference or generation was initiated. Generation begins only through the
user's frontend action; previous failed/cancelled runs remain terminal.
