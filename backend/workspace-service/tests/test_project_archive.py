"""Focused archive acceptance: disposable PostgreSQL and real runtime RLS."""
from uuid import uuid4

import psycopg

from app.b06_service import archive_project
from fastapi import HTTPException
import pytest

from test_p0_delegation import case, b056_pg, pytestmark, USER_A, USER_B


def test_archive_permissions_lifecycle_and_cleanup(case):
    c = case
    api, user, ctx = c['api'], c['user'], c['ctx']
    project, run = c['project']['id'], ctx['run_id']
    path = '/projects/' + project + '/archive'
    assert api.post(path).status_code == 401
    assert api.post(path, headers=c['service']).status_code == 401
    with pytest.raises(HTTPException) as denied:
        archive_project(USER_B, project, c['db']['runtime_dsn'])
    assert denied.value.status_code == 404
    assert api.post(path, headers=user).status_code == 409
    with psycopg.connect(c['db']['admin_dsn']) as db:
        db.execute("UPDATE orchestration.agent_runs SET status='cancelled' WHERE id=%s", (run,))
        command = db.execute("""INSERT INTO orchestration.integration_commands
            (actor,run_id,assignment_id,kind,status,cleanup_status)
            SELECT user_id,run_id,id,'cancel','applied','pending'
            FROM orchestration.run_delegation_grants WHERE run_id=%s LIMIT 1 RETURNING id""", (run,)).fetchone()[0]
    assert 'cleanup' in api.post(path, headers=user).json()['detail']
    with psycopg.connect(c['db']['admin_dsn']) as db:
        db.execute("UPDATE orchestration.integration_commands SET cleanup_status='complete' WHERE id=%s", (command,))
        db.execute("""INSERT INTO workspace.application_databases(project_id,database_name,role_name,status)
            VALUES (%s,%s,%s,'pending')""", (project, 'db_' + uuid4().hex, 'role_' + uuid4().hex))
    assert 'database lifecycle' in api.post(path, headers=user).json()['detail']
    with psycopg.connect(c['db']['admin_dsn']) as db:
        db.execute("UPDATE workspace.application_databases SET status='provisioning' WHERE project_id=%s", (project,))
        db.execute("UPDATE workspace.application_databases SET status='ready',secret_ref='vault:test' WHERE project_id=%s", (project,))
        build = db.execute("INSERT INTO build.builds(project_id,status,sandbox_id) VALUES (%s,'succeeded','test-sandbox') RETURNING id", (project,)).fetchone()[0]
    assert 'sandbox' in api.post(path, headers=user).json()['detail']
    with psycopg.connect(c['db']['admin_dsn']) as db:
        db.execute("UPDATE build.builds SET sandbox_id=NULL WHERE id=%s", (build,))
        preview = db.execute("""INSERT INTO orchestration.integration_commands
            (actor,run_id,assignment_id,kind,status,cleanup_status)
            SELECT user_id,run_id,id,'preview_start','applied','complete'
            FROM orchestration.run_delegation_grants WHERE run_id=%s LIMIT 1 RETURNING id""", (run,)).fetchone()[0]
    assert 'preview' in api.post(path, headers=user).json()['detail']
    with psycopg.connect(c['db']['admin_dsn']) as db:
        db.execute("""INSERT INTO orchestration.integration_commands
            (actor,run_id,assignment_id,kind,status,cleanup_status,created_at)
            SELECT actor,run_id,assignment_id,'preview_stop','applied','complete',created_at+interval '1 second'
            FROM orchestration.integration_commands WHERE id=%s""", (preview,))
    result = api.post(path, headers=user)
    assert result.status_code == 200, result.text
    assert result.json() == {'id': project, 'status': 'archived'}
    assert api.post(path, headers=user).status_code == 200
    assert api.get('/projects/' + project, headers=user).json()['snapshot_id'] == ctx['base_revision']
    with psycopg.connect(c['db']['admin_dsn']) as db:
        assert db.execute("SELECT status FROM workspace.application_databases WHERE project_id=%s", (project,)).fetchone()[0] == 'ready'
    fresh = user | {'Idempotency-Key': str(uuid4())}
    assert api.post('/projects/' + project + '/runs', headers=fresh, json={'prompt': 'Build another task manager'}).status_code == 404
    assert api.post('/projects/' + project + '/reopen', headers=user).json()['status'] == 'active'


def test_archive_requires_creator_or_workspace_admin(case):
    c = case
    project = c['project']['id']
    with psycopg.connect(c['db']['admin_dsn']) as db:
        db.execute("INSERT INTO workspace.workspace_members(workspace_id,user_id,role) VALUES (%s,%s,'member')",
                   (c['project']['workspace_id'], USER_B))
    with pytest.raises(HTTPException) as denied:
        archive_project(USER_B, project, c['db']['runtime_dsn'])
    assert denied.value.status_code == 403


def test_archive_blocks_other_members_cleanup_history(case):
    c = case
    project = c['project']['id']
    with psycopg.connect(c['db']['admin_dsn']) as db:
        db.execute("INSERT INTO workspace.workspace_members(workspace_id,user_id,role) VALUES (%s,%s,'member')",
                   (c['project']['workspace_id'], USER_B))
        db.execute("UPDATE orchestration.agent_runs SET status='cancelled',user_id=%s WHERE id=%s", (USER_B, c['ctx']['run_id']))
    result = c['api'].post('/projects/' + project + '/archive', headers=c['user'])
    assert result.status_code == 409
    assert 'Another member' in result.json()['detail']
