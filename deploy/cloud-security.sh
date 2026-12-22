#!/usr/bin/env bash
set -euo pipefail
stat -c '%a %n' "$HOME/webx/shared" "$HOME/webx/shared/".env.*
ss -lntH | awk '{print $4}'
echo 'Available security updates (cached APT metadata):'
apt list --upgradable 2>/dev/null | grep -c -- '-security' || true
test ! -f /var/run/reboot-required || cat /var/run/reboot-required
docker exec -i webx-azure-workspace-1 python - <<'PY'
import httpx
from app.config import Settings
s=Settings()
print('cors_origins',s.cors_origin_list)
print('session_secret_configured',bool(s.session_secret))
print('internal_key_configured',bool(s.internal_service_key))
for method,url in [('POST','http://build:8002/builds'),('POST','http://ai:8001/internal/runs'),('GET','http://workspace:8000/projects')]:
    r=httpx.request(method,url,json={} if method=='POST' else None,timeout=15)
    print('unauthenticated',url,r.status_code)
    assert r.status_code in (401,403), 'Unexpected unauthenticated response'
r=httpx.options('http://workspace:8000/projects',headers={'Origin':'https://untrusted.example','Access-Control-Request-Method':'GET'})
assert 'access-control-allow-origin' not in r.headers
print('UNTRUSTED_CORS_ORIGIN_DENIED')
PY
