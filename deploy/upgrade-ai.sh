#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/webx/releases/webx-demo-20261222-01/Webx-Studio"
c=(docker compose --env-file .env.azure -f compose.azure.yaml -p webx-azure)
test "$(docker exec webx-azure-postgres-1 psql -U postgres -d webx_mvp -Atqc "SELECT count(*) FROM orchestration.agent_runs WHERE status IN ('pending','running','awaiting_user_approval')")" = 0
docker exec webx-azure-ai-1 python -c "import sqlite3; c=sqlite3.connect('file:/state/orchestrator.sqlite3?mode=ro',uri=True); assert c.execute(\"select count(*) from runs where status not in ('approved','rejected','failed','cancelled')\").fetchone()[0]==0, 'Active AI run'"
docker exec webx-azure-build-1 python -c "import sqlite3; c=sqlite3.connect('file:/state/build-operations.sqlite3?mode=ro',uri=True); assert c.execute(\"select count(*) from operations where status in ('queued','starting') or (kind='build' and status='running')\").fetchone()[0]==0, 'Active build'"
"${c[@]}" build ai
"${c[@]}" up -d --no-deps ai
for attempt in {1..30}; do
  if "${c[@]}" exec -T workspace python -c "import httpx; httpx.get('http://ai:8001/health',timeout=5).raise_for_status()" 2>/dev/null; then echo AI_HEALTH_OK; exit 0; fi
  sleep 2
done
exit 1
