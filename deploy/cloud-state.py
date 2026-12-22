"""Sanitized read-only cloud evidence; run on the VM host."""
import json
import re
import subprocess

def run(*args):
    return subprocess.check_output(args, stderr=subprocess.STDOUT, text=True)

for service in ('workspace', 'ai', 'build', 'frontend'):
    logs = run('docker', 'logs', '--since', '30m', '--tail', '1000', 'webx-azure-'+service+'-1')
    counts = {name: len(re.findall(pattern, logs, re.I)) for name, pattern in {
        'tracebacks': r'Traceback \(most recent call last\)',
        'HTTP_5xx': r'HTTP/1\.[01][" ]+5\d\d',
        'timeouts': r'ReadTimeout|ConnectTimeout|PoolTimeout',
        'provider_requests': r'\[REQUEST\]',
    }.items()}
    print(service, json.dumps(counts))
print(run('docker','exec','webx-azure-ai-1','python','-c',
    "import os; from urllib.parse import urlsplit; print({k:os.getenv(k,'unset') for k in ('AGENT_MODEL_PROVIDER','GEMINI_CODING_MODEL','GEMINI_FALLBACK_MODEL','GEMINI_MAX_OUTPUT_TOKENS')}); print('provider_host',urlsplit(os.getenv('GEMINI_BASE_URL','')).hostname)"))
print(run('docker','exec','webx-azure-build-1','python','-c',
    "import sqlite3,json; c=sqlite3.connect('file:/state/build-operations.sqlite3?mode=ro',uri=True); print('recent_operations', c.execute('select kind,status,cleanup_status from operations order by rowid desc limit 5').fetchall()); results=[json.loads(r[0]) for r in c.execute(\"select result from operations where kind='build' and result is not null\")]; print('build_checks', [[(x.get('name'),x.get('passed')) for x in r.get('checks',[])] for r in results])"))
