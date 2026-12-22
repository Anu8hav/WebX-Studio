"""Print only structured progress and sanitized provider diagnostics from persisted AI state."""
import json
import re
import sqlite3
import os
from pathlib import Path

c=sqlite3.connect('file:/state/orchestrator.sqlite3?mode=ro',uri=True)
for rid,status,state in c.execute('select run_id,status,state_json from runs order by created_at desc limit 2'):
    data=json.loads(state)
    print('RUN',rid,status,'state',data.get('status'))
    checkpoint=Path(os.getenv('CHECKPOINTS_DIR','/app/checkpoints')) / (rid+'.json')
    if checkpoint.is_file():
        saved=json.loads(checkpoint.read_text())
        print('CHECKPOINT',saved.get('status'),'files',len(saved.get('files',{})),
              'completed_batches',len(saved.get('completed_batches',[])))
    for stage,state,message,meta in c.execute('select stage,state,message,metadata_json from events where run_id=? order by sequence',(rid,)):
        metadata=json.loads(meta)
        event=metadata.get('router_event')
        if event in ('REQUEST','PROVIDER_ERROR','RATE_LIMIT','BACKOFF'):
            # Router-created metadata only. No raw prompts, output, arbitrary exception text or URLs.
            fields=re.findall(r'(?:role|model|http_status|stage|attempt|duration_seconds|outcome|error_types)=[A-Za-z0-9_.:,=-]+',message)
            print(stage,state,event,' '.join(fields))
            if 'Daily quota' in message or 'daily quota' in message:
                print('PROVIDER_CAUSE daily_quota_exhausted')
    error=data.get('error','')
    if error:
        print('ERROR_CATEGORY',type(error).__name__, 'schema' if 'schema' in str(error).lower() else 'other')
