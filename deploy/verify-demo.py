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
import argparse
import os
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.env.mvp.demo-state'
BASE = 'http://127.0.0.1:13000/api/workspace'
PROMPT = '[WEBX_DEMO_QUICKNOTES_V1] QuickNotes deterministic fixture demo. No AI inference. Vue/FastAPI/PostgreSQL-ready source; Daytona preview uses isolated SQLite.'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default=BASE)
    parser.add_argument('--state', type=Path, default=STATE)
    parser.add_argument('--cleanup', action='store_true')
    parser.add_argument('--live-small', action='store_true', help='Explicit authorized live inference, never fixture fallback')
    parser.add_argument('--new-run', action='store_true')
    parser.add_argument('--restart-preview', action='store_true')
    args = parser.parse_args()
    state_path = args.state
    assert state_path.name.startswith('.env.'), 'Private state must use an excluded .env.* filename'
    saved = json.loads(state_path.read_text()) if state_path.exists() else {}
    mode = 'live' if args.live_small else 'demo'
    assert saved.get('mode', mode) == mode, 'Cannot reuse state across generation modes'
    saved['mode'] = mode
    prompt = ("Build QuickNotes, a tiny notes CRUD app using Vue 3, FastAPI and PostgreSQL-ready SQLAlchemy with isolated SQLite preview. "
              "No accounts or extra features. Note fields: id, title, content. API /api/v1/notes: GET list, POST returns 201, "
              "PUT /{id} updates title/content, DELETE /{id} returns {deleted:true}. UI heading QuickNotes. "
              "Use the smallest complete file set, no extra components or optional dependencies. Include offline backend tests."
              if args.live_small else PROMPT)
    client = httpx.Client(base_url=args.base, timeout=45, follow_redirects=False, trust_env=False)
    def persist():
        state_path.touch(mode=0o600, exist_ok=True)
        os.chmod(state_path, 0o600)
        state_path.write_text(json.dumps(saved), encoding='utf-8')
    def call(method, path, body=None, keyed=False):
        headers = {'Idempotency-Key': str(uuid.uuid4())} if keyed else {}
        response = client.request(method,path,json=body,headers=headers)
        if response.status_code >= 300:
            raise RuntimeError(f'{method} {path}: HTTP {response.status_code}')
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
                raise RuntimeError(mode+' run ended: '+state['status'])
            if (state.get('phase')==target or state['status']==target) and (target!='awaiting_plan' or state.get('plan')):
                return state
            time.sleep(3)
        raise RuntimeError('Timed out waiting for '+target)

    if not saved.get('email'):
        saved.update(email='demo-'+uuid.uuid4().hex+'@example.test',password=secrets.token_urlsafe(24))
        call('POST','/auth/register',{'email':saved['email'],'password':saved['password']})
        persist()
    session=call('POST','/auth/login',{'email':saved['email'],'password':saved['password']})
    client.headers['Authorization']='Bearer '+session['access_token']
    if not saved.get('project'):
        workspace=call('POST','/workspaces',{'name':'QuickNotes demonstration'})
        project=call('POST','/projects',{'workspace_id':workspace['id'],'name':'QuickNotes — '+mode+' acceptance','description':prompt,'framework':'vue-fastapi-postgres'},True)
        saved['project']=project['id']; persist()
    project_path='/projects/'+saved['project']
    # A separate authenticated tenant must not read either project metadata or source.
    with httpx.Client(base_url=args.base, timeout=45, trust_env=False) as other:
        identity={'email':'isolation-'+uuid.uuid4().hex+'@example.test','password':secrets.token_urlsafe(24)}
        assert other.post('/auth/register',json=identity).status_code in (200,201)
        other_session=other.post('/auth/login',json=identity)
        assert other_session.status_code==200
        other.headers['Authorization']='Bearer '+other_session.json()['access_token']
        for path in (project_path, project_path+'/source'):
            assert other.get(path).status_code in (403,404), 'Cross-tenant project access was allowed'
    print('AUTH_AND_TENANT_ISOLATION_VERIFIED',flush=True)
    if '--new-run' in sys.argv and saved.get('run'):
        old=call('GET',project_path+'/runs/'+saved['run'])
        assert old['status'] in ('failed','cancelled'), 'Only a terminal failed demo may be replaced with a new authorized run'
        for key in ('run','plan_approved','revision','source_hash','preview_command','preview_url','verified_at'):
            saved.pop(key,None)
        persist()
    if not saved.get('run'):
        run=call('POST',project_path+'/runs',{'prompt':prompt},True)
        assert run['dispatched'], 'Demo dispatch was not delivered'
        saved['run']=run['run_id']; persist()
    run_path=project_path+'/runs/'+saved['run']
    current=call('GET',run_path)
    if current['status'] in ('pending','running'):
        if not saved.get('plan_approved'):
            current=poll_run('awaiting_plan',360 if args.live_small else 60)
            if not args.live_small:
                assert 'DEMO MODE' in current['plan']['summary']
            else:
                assert 'DEMO MODE' not in current['plan']['summary']
            call('POST',run_path+'/plan-approval',{'expected_plan_hash':current['plan_hash'],'approved':True,'revise':False},True)
            saved['plan_approved']=True; persist()
            print('PLAN_APPROVED_BY_AUTHENTICATED_TEST_USER',flush=True)
        current=poll_run('awaiting_user_approval')
    if current['status']=='awaiting_user_approval':
        candidate=call('GET',project_path+'/candidates/'+current['candidate_id'])
        assert candidate['source_hash']==current['source_hash'] and candidate['base_revision']==current['base_revision']
        assert len(candidate['files']) >= (5 if args.live_small else 12)
        for f in candidate['files']:
            assert hashlib.sha256(f['content'].encode()).hexdigest()==f['content_hash']
        if not args.live_small:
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
    if args.cleanup:
        call('POST',run_path+'/preview/stop',keyed=True)
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            stopped=call('GET',run_path+'/preview/status')
            if stopped['status'] in ('stopped','not_started'):
                saved.pop('preview_url',None)
                saved['cleanup_verified']=True
                persist()
                print('PREVIEW_STOP_CONFIRMED',flush=True)
                break
            time.sleep(3)
        else:
            raise RuntimeError('Preview cleanup not confirmed')
    print('Private acceptance state retained outside Git',flush=True)


if __name__=='__main__':
    main()
