#!/usr/bin/env bash
# Read-only health and isolation checks; never initializes or recreates services.
set -euo pipefail
cd "${1:-$HOME/webx/releases/webx-demo-20261222-01/Webx-Studio}"
compose=(docker compose --env-file .env.azure -f compose.azure.yaml -p webx-azure)
"${compose[@]}" config --quiet
"${compose[@]}" ps
"${compose[@]}" exec -T workspace python - <<'PY'
import httpx
for url in ('http://workspace:8000/ready', 'http://ai:8001/health', 'http://build:8002/health', 'http://frontend:3000/', 'http://frontend:3000/api/workspace/ready'):
    r = httpx.get(url, timeout=15)
    print(url, r.status_code)
    r.raise_for_status()
PY
"${compose[@]}" exec -T postgres psql -U postgres -d webx_mvp -v ON_ERROR_STOP=1 -At <<'SQL'
SELECT 'schema=' || nspname FROM pg_namespace WHERE nspname NOT LIKE 'pg_%' AND nspname <> 'information_schema' ORDER BY nspname;
SELECT 'role=' || rolname || ',super=' || rolsuper || ',bypassrls=' || rolbypassrls FROM pg_roles WHERE rolname LIKE 'site_studio_%' ORDER BY rolname;
SELECT 'active_runs=' || count(*) FROM orchestration.agent_runs WHERE status IN ('pending','running','awaiting_user_approval');
SELECT 'integration_commands=' || (to_regclass('orchestration.integration_commands') IS NOT NULL);
SELECT 'rls_tables=' || count(*) FROM pg_class WHERE relrowsecurity;
SQL
docker inspect --format '{{.Name}} {{range .Mounts}}{{.Type}}:{{.Destination}} {{end}} ports={{json .HostConfig.PortBindings}}' webx-azure-postgres-1 webx-azure-ai-1 webx-azure-build-1 webx-azure-workspace-1 webx-azure-frontend-1
