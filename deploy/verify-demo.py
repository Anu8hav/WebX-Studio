"""Authorized real demo acceptance. Uses a dedicated user; never calls an LLM.

Starts real Build/Daytona operations through authenticated Workspace APIs. Leaves
the preview available for inspection. Private session artifacts stay gitignored.
"""
import hashlib
import json
import secrets
import time
import uuid
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.env.mvp.demo-state'
BASE = 'http://127.0.0.1:13000/api/workspace'
PROMPT = '[WEBX_DEMO_QUICKNOTES_V1] QuickNotes deterministic fixture demo. No AI inference. Vue/FastAPI/PostgreSQL-ready source; Daytona preview uses isolated SQLite.'


def main():
    saved = json.loads(STATE.read_text()) if STATE.exists() else {}
    client = httpx.Client(base_url=BASE, timeout=45, follow_redirects=False, trust_env=False)
    def persist():
        STATE.write_text(json.dumps(saved), encoding='utf-8')
    def call(method, path, body=None, keyed=False):
        headers = {'Idempotency-Key': str(uuid.uuid4())} if keyed else {}
        response = client.request(method,path,json=body,headers=headers)
        if response.status_code >= 300:
            detail = response.json().get('detail')
            raise RuntimeError(f'{method} {path}: HTTP {response.status_code}: {detail}')
        return response.json()
    def poll_run(target, timeout=900):
        deadline=time.monotonic()+timeout
        last=None
        while time.monotonic()<deadline:
            state=call('GET',run_path)
            observation=(state['status'],state['phase'])
            if observation!=last:
                print('RUN',observation,flush=True); last=observation
            if state['status'] in ('failed','cancelled'):
                raise RuntimeError('Demo run ended: '+state['status'])
            if (state.get('phase')==target or state['status']==target) and (target!='awaiting_plan' or state.get('plan')):
                return state
            time.sleep(3)
        raise RuntimeError('Timed out waiting for '+target)

    if not saved:
        saved.update(email='demo-'+uuid.uuid4().hex+'@example.test',password=secrets.token_urlsafe(24))
        call('POST','/auth/register',{'email':saved['email'],'password':saved['password']})
        persist()
    session=call('POST','/auth/login',{'email':saved['email'],'password':saved['password']})
    client.headers['Authorization']='Bearer '+session['access_token']
    if not saved.get('project'):
        workspace=call('POST','/workspaces',{'name':'QuickNotes demonstration'})
        project=call('POST','/projects',{'workspace_id':workspace['id'],'name':'QuickNotes — Demo fixture','description':PROMPT,'framework':'vue-fastapi-postgres'},True)
        saved['project']=project['id']; persist()
    project_path='/projects/'+saved['project']
    if '--new-run' in sys.argv and saved.get('run'):
        old=call('GET',project_path+'/runs/'+saved['run'])
        assert old['status'] in ('failed','cancelled'), 'Only a terminal failed demo may be replaced with a new authorized run'
        for key in ('run','plan_approved','revision','source_hash','preview_command','preview_url','verified_at'):
            saved.pop(key,None)
        persist()
    if not saved.get('run'):
        run=call('POST',project_path+'/runs',{'prompt':PROMPT},True)
        assert run['dispatched'], 'Demo dispatch was not delivered'
        saved['run']=run['run_id']; persist()
    run_path=project_path+'/runs/'+saved['run']
    current=call('GET',run_path)
    if current['status'] in ('pending','running'):
        if not saved.get('plan_approved'):
            current=poll_run('awaiting_plan',60)
            assert 'DEMO MODE' in current['plan']['summary']
            call('POST',run_path+'/plan-approval',{'expected_plan_hash':current['plan_hash'],'approved':True,'revise':False},True)
            saved['plan_approved']=True; persist()
            print('PLAN_APPROVED_BY_AUTHENTICATED_DEMO_USER',flush=True)
        current=poll_run('awaiting_user_approval')
    if current['status']=='awaiting_user_approval':
        candidate=call('GET',project_path+'/candidates/'+current['candidate_id'])
        assert candidate['source_hash']==current['source_hash'] and candidate['base_revision']==current['base_revision']
        assert len(candidate['files']) >= 12
        for f in candidate['files']:
            assert hashlib.sha256(f['content'].encode()).hexdigest()==f['content_hash']
        assert any(f['path']=='README.md' and 'deterministic' in f['content'] for f in candidate['files'])
        receipt=call('PATCH',project_path+'/files',dict(project_id=saved['project'],expected_revision=candidate['base_revision'],run_id=saved['run'],candidate_id=candidate['candidate_id'],source_hash=candidate['source_hash'],approved=True))
        assert receipt['committed']
        saved.update(revision=receipt['revision_id'],source_hash=receipt['source_hash'],file_count=len(candidate['files'])); persist()
        print('USER_COMMIT_VERIFIED',len(candidate['files']),'files',flush=True)
    current=poll_run('completed',60)
    call('POST',project_path+'/reopen')
    head=call('GET',project_path)
    source=call('GET',project_path+'/source?revision_id='+head['snapshot_id'])
    assert head['snapshot_id']==saved['revision'] and source['source_hash']==saved['source_hash']
    print('SAVED_SOURCE_REOPENED',flush=True)
    # Restore receipt-bound preview authority, never generation for completed runs.
    call('POST',run_path+'/resume')
    if '--restart-preview' in sys.argv:
        call('POST',run_path+'/preview/stop',keyed=True)
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            stopped=call('GET',run_path+'/preview/status')
            if stopped['status'] in ('stopped','not_started'): break
            time.sleep(3)
        else: raise RuntimeError('Preview cleanup was not confirmed; restart blocked')
    preview=call('GET',run_path+'/preview/status')
    if preview['status']!='running':
        ack=call('POST',run_path+'/preview/start',{'candidate_id':current['candidate_id'],'source_hash':current['source_hash']},True)
        saved['preview_command']=ack['command_id']; persist()
        deadline=time.monotonic()+600
        started=time.monotonic()
        last=None
        while time.monotonic()<deadline:
            preview=call('GET',run_path+'/preview/status')
            if preview['status']!=last:
                print('PREVIEW',preview['status'],flush=True); last=preview['status']
            if preview['status']=='running': break
            if preview['status'] in ('failed','expired','stopped') and time.monotonic()-started>30:
                raise RuntimeError('Preview ended: '+preview['status'])
            time.sleep(3)
        else: raise RuntimeError('Preview startup timeout')
    url=call('GET',run_path+'/preview/url')['preview_url']
    parsed=urlsplit(url)
    assert parsed.scheme=='https' and not parsed.username and not parsed.password
    # Use a separate client; platform bearer must never reach a preview origin.
    with httpx.Client(timeout=30,follow_redirects=True,trust_env=False) as preview_client:
        page=preview_client.get(url)
        assert page.status_code==200 and 'QuickNotes' in page.text, 'Actual preview HTML did not load'
        # Signed query authorization must also accompany Vite-proxied API requests.
        api_base=f'{parsed.scheme}://{parsed.netloc}/api/v1/notes'
        query=('?'+parsed.query) if parsed.query else ''
        note=preview_client.post(api_base+query,json={'title':'Demo acceptance','content':'Saved by the actual FastAPI preview'})
        assert note.status_code==201, f'Preview create note HTTP {note.status_code}'
        note=note.json()
        listed=preview_client.get(api_base+query)
        assert listed.status_code==200 and any(n['id']==note['id'] for n in listed.json())
        edited=preview_client.put(api_base+'/'+str(note['id'])+query,json={'title':'Demo edited','content':'Persistence verified'})
        assert edited.status_code==200 and edited.json()['title']=='Demo edited'
        assert preview_client.get(api_base+query).json()[0]['title']=='Demo edited'
        deleted=preview_client.delete(api_base+'/'+str(note['id'])+query)
        assert deleted.status_code==200 and deleted.json()['deleted']
    saved['preview_url']=url
    saved['verified_at']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()); persist()
    print('PASS_ACTUAL_DAYTONA_HTML_AND_NOTE_CRUD',flush=True)
    print('PROJECT',saved['project'],'RUN',saved['run'],flush=True)
    print('Credentials and signed URL saved only in ignored .env.mvp.demo-state',flush=True)


if __name__=='__main__':
    main()
