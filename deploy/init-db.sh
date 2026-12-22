#!/bin/sh
set -eu
for migration in /docker-entrypoint-initdb.d/migrations/*.sql; do
  psql -v ON_ERROR_STOP=1 --username postgres --dbname webx_mvp -f "$migration"
done
psql -v ON_ERROR_STOP=1 --username postgres --dbname webx_mvp \
  -v runtime_password="$RUNTIME_PASSWORD" -v auth_password="$AUTH_PASSWORD" <<'SQL'
ALTER ROLE site_studio_runtime PASSWORD :'runtime_password';
ALTER ROLE site_studio_auth PASSWORD :'auth_password';
SQL
