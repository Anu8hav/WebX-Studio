# AI generation reliability hotfix

## Changes in AI_Web

- `app/graph.py`: deterministic one-file batches; retain all architecture fields
  except the duplicated batch schedule. Keep compliance rules, original brief and
  prior-file route/export summaries. Require the exact requested output paths.
  Record completed batch/file counts and elapsed milliseconds.
- `app/llm_router.py`: configurable output budget; reject `MAX_TOKENS` even if the
  partial response parses. Record HTTP status, transport/timeout subtype, duration,
  request character count and response bytes through persisted run events. Omit raw
  provider bodies from errors. Existing finite retry/fallback counters remain bounded.
- `app/settings.py`, `.env.example`: `GEMINI_MAX_OUTPUT_TOKENS=8192`, validated
  between 1024 and 32768. Existing `GEMINI_CODING_MODEL`, `GEMINI_FALLBACK_MODEL`
  and `MODEL_TIMEOUT_SECONDS` remain the configuration controls; no key changes.
- `app/integration_commands.py`: acknowledge a plan when its exact command ID is
  present in a durable graph checkpoint, including during generation. Later generation
  failure cannot undo that acknowledgement. No acknowledgement before durable application.
- `tests/test_generation_reliability.py`, `tests/test_orchestration.py`: focused
  offline tests and batch-aware mocked output fixture.

Checkpoint writes remain atomic. Legacy grouped outputs can satisfy split batches
only when saved successful response metadata and stored files agree. Incomplete
responses do not replace previously completed batches. A single file exceeding the
token budget fails explicitly; this hotfix does not claim every possible file fits.
One-file batching increases request count; the existing cooldown remains enforced.

## Cancelled checkpoint

Run `022ed38f-4fa1-4f5f-9712-44e6106e1378` retains 14 unapproved files from two
successful batches. These are local generation artifacts, not an approved Workspace
revision. New runs read their own authorized base and checkpoint namespace.
There is no existing authorized cross-run checkpoint import path; the checkpoint
does not carry sufficient project/base provenance for a blind copy. Do not rename
it, copy it under a new run ID, reactivate the cancelled run, or claim its files
are saved project source. Reuse would require an explicit authenticated import
through the new run's candidate and user-approval pipeline, with ownership/base
validation. That separate feature was not added to this deadline hotfix.

## Verification

Focused mocked execution: **14 passed, 23 deselected**. Tests block external HTTP
transports and cover output limits, exact file coverage, compact context, preserved
checkpoint files, sanitized timeout/HTTP outcomes, bounded retries, model configuration,
durable acknowledgement during generation and after generation failure, existing
checkpoint persistence, provider fallback and authenticated dispatch-to-candidate flow.
No live inference, Daytona operation, DB/frontend/Build change, container restart,
commit or push was performed for this hotfix.

Repeat from the AI checkout:

```powershell
.venv/Scripts/python.exe -m pytest -q tests/test_generation_reliability.py tests/test_final_integration.py::test_dispatch_plan_candidate_and_completed_recovery tests/test_orchestration.py -k 'generation_reliability or dispatch_plan_candidate_and_completed_recovery or checkpoint_store_persists or router_fallback_chain'
```

## Rebuild only AI (prepared; not executed)

Run in `D:\projects\Webx-Studio` after confirming no other active generation needs
the current AI process. Recreating AI interrupts its in-memory tasks. The specified
cancelled run must remain cancelled.

```powershell
Set-Location D:\projects\Webx-Studio
docker compose build ai
docker compose up -d --no-deps ai
docker compose ps ai
docker compose exec -T ai python -c "import httpx; r=httpx.get('http://127.0.0.1:8001/health',timeout=10); print('AI health HTTP',r.status_code); r.raise_for_status()"
```

These commands retain the existing AI volume and do not recreate PostgreSQL,
Workspace, Build or frontend. Do not run `docker compose down` or delete volumes.
Health is liveness/configuration evidence, not live model-generation acceptance.
