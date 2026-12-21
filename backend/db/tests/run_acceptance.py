"""Fresh disposable PG16 acceptance, including simultaneous TCP connections.

Requires Python 3 and Docker. Uses only the standard library; no production DBs.
"""
from pathlib import Path
import hashlib
import os
import secrets
import subprocess
import tempfile
import time


DB = Path(__file__).resolve().parents[1]
# SHA-256 after CRLF -> LF only. Schema: HEAD 21d07d5; migrations 0001-0007:
# reviewed staged blobs; 0008: reviewed new file. Pins are fixed constants; acceptance
# hashes working files and never regenerates expected values.
PRESERVED = {
    "schema.sql": "A3BC5B8D206B0F3EAB2A87DF7DDA65D0FF756CC8550CE1543435BF95B73E0B8F",
    "migrations/0001_baseline.sql": "8511D639779F33E6549B911A7110C90915119C082EE01756058AF54FF1C4F9A1",
    "migrations/0002_integrity.sql": "8E59E860B5E40D20650D62774D1913D7EEDB26474DECF7A638FF71C2F956E83A",
    "migrations/0003_rbac_rls.sql": "BBF705EC8B8E2C653C20EFC1224169A789C2B208BBCE3114FD41B213E5BF6FCD",
    "migrations/0004_privacy.sql": "10C41D332F95278DB4F6ACB0326888F519F3354AD0F4D0C61615352BA30ACAFE",
    "migrations/0005_security_final.sql": "0D3BF91ABEBBE8CB0279FC572E26CEEF0F67045AD3136DD61CC9BAD605E226D4",
    "migrations/0006_backend_integration.sql": "7E5625A407F8ED2DF93802945706D0261E7546A2D00CB3B56754B4519C809D25",
    "migrations/0007_backend_integrity.sql": "1511FB41F5AE83098A6A35E810C6E55669E135CE81D67A34DF6E65403D9A42B6",
    "migrations/0008_application_databases.sql": "7D645267C5CF7460472450367C9A2A7246E9F3A4AC109CBA78447229F5C538EC",
}


def run(*args, sql=None):
    result = subprocess.run(args, input=sql, text=True, encoding="utf-8",
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(result.stdout)
    return result.stdout.strip()


def verify_preserved_files():
    for path, expected in PRESERVED.items():
        actual = hashlib.sha256((DB / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
        if actual != expected:
            raise RuntimeError(f"Preservation checksum failed: {path}")
    print("PASS: original schema and migrations 0001-0008 LF-canonical checksums")


def apply_sql_files(container, paths, logs, database="acceptance", log_prefix=""):
    for path in paths:
        relative = path.relative_to(DB).as_posix()
        result = subprocess.run(
            ["docker", "exec", container, "psql", "-X", "-U", "acceptance_owner",
             "-d", database, "-v", "ON_ERROR_STOP=1", "-f", "/acceptance/" + relative],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        (logs / (log_prefix + path.name + ".log")).write_text(result.stdout, encoding="utf-8")
        if result.returncode:
            raise RuntimeError(f"{relative} failed:\n" + result.stdout[-6000:])
        print("PASS: " + relative)


class Connection:
    def __init__(self, container, role, password):
        self.process = subprocess.Popen(
            ["docker", "exec", "-i", "-e", f"PGPASSWORD={password}", container,
             "psql", "-X", "-qAt", "-h", "127.0.0.1", "-U", role, "-d", "acceptance",
             "-v", "ON_ERROR_STOP=1"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", bufsize=1)
        self.role = role
        self.pid = self.query("SELECT pg_backend_pid();")[0]
        self.check(f"session_user = '{role}' AND current_user = '{role}'", "actual restricted login")

    def query(self, sql):
        marker = "done_" + secrets.token_hex(8)
        self.process.stdin.write(sql + f"\n\\echo {marker}\n")
        self.process.stdin.flush()
        lines = []
        for line in self.process.stdout:
            line = line.strip()
            if line == marker:
                return lines
            lines.append(line)
        raise RuntimeError(f"{self.role}: connection failed: " + "\n".join(lines))

    def check(self, condition, label):
        if self.query(f"SELECT ({condition})::int;") != ["1"]:
            raise RuntimeError(f"{self.role}: {label}")

    def close(self):
        if self.process.poll() is None:
            try:
                self.process.stdin.write("\\q\n")
                self.process.stdin.flush()
                self.process.communicate(timeout=10)
            except (BrokenPipeError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.communicate()


def connection_tests(container, admin):
    # All passwords are generated for this disposable cluster, never checked in.
    credentials = {role: secrets.token_urlsafe(32) for role in (
        "site_studio_runtime", "site_studio_auth", "accept_worker_a", "accept_worker_b")}
    provisioning = []
    for role, password in credentials.items():
        if role.startswith("accept_worker_"):
            provisioning.append(
                f"CREATE ROLE {role} LOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB "
                f"NOCREATEROLE PASSWORD '{password}' IN ROLE site_studio_worker;")
        else:
            provisioning.append(f"ALTER ROLE {role} PASSWORD '{password}';")
    admin("\n".join(provisioning))
    connections = []
    try:
        def connect(role):
            conn = Connection(container, role, credentials[role])
            connections.append(conn)
            return conn

        a, b = connect("site_studio_runtime"), connect("site_studio_runtime")
        user_a = "aaaaaaaa-0002-0000-0000-000000000002"
        user_b = "bbbbbbbb-0002-0000-0000-000000000002"
        project_a = "aaaaaaaa-2000-0000-0000-000000000001"
        project_b = "bbbbbbbb-2000-0000-0000-000000000001"
        run_a = "aaaaaaaa-4000-0000-0000-000000000001"
        a.query(f"BEGIN; SET LOCAL app.user_id='{user_a}'; SET LOCAL app.is_platform_admin='true';")
        b.query(f"BEGIN; SET LOCAL app.user_id='{user_b}'; SET LOCAL app.is_platform_admin='false';")
        a.check(f"EXISTS(SELECT 1 FROM workspace.projects WHERE id='{project_a}') AND "
                f"NOT EXISTS(SELECT 1 FROM workspace.projects WHERE id='{project_b}')",
                "admin plane cannot bypass cross-workspace isolation")
        b.check(f"app.current_user_id()='{user_b}' AND NOT app.is_platform_admin() AND "
                f"NOT EXISTS(SELECT 1 FROM workspace.projects WHERE id='{project_a}')",
                "independent user and admin settings")
        a.query("ROLLBACK;")
        a.check("app.current_user_id() IS NULL AND NOT app.is_platform_admin() AND "
                "NOT EXISTS(SELECT 1 FROM workspace.projects)", "rollback clears pooled identity")
        b.check(f"app.current_user_id()='{user_b}'", "rollback on another connection does not leak")
        a.query(f"BEGIN; SET LOCAL app.user_id='{user_b}'; SET LOCAL app.is_platform_admin='false';")
        a.check(f"EXISTS(SELECT 1 FROM workspace.projects WHERE id='{project_b}') AND "
                f"NOT EXISTS(SELECT 1 FROM workspace.projects WHERE id='{project_a}')",
                "same backend reused by another user")
        a.query("COMMIT;")
        b.query("COMMIT;")
        for conn in (a, b):
            conn.check("app.current_user_id() IS NULL AND NOT app.is_platform_admin()", "commit clears identity")

        a.query(f"BEGIN; SET LOCAL app.user_id='{user_a}'; SET LOCAL app.is_platform_admin='false';")
        run_b = a.query(
            f"INSERT INTO orchestration.agent_runs(project_id,user_id,prompt) VALUES "
            f"('{project_a}','{user_a}','connection test fixture') RETURNING id;")[0]
        a.query(f"SELECT app.assign_worker_job('run','{run_a}','accept_worker_a');"
                f"SELECT app.assign_worker_job('run','{run_b}','accept_worker_b'); COMMIT;")
        wa, wb = connect("accept_worker_a"), connect("accept_worker_b")
        for conn in (wa, wb):
            conn.query(f"BEGIN; SET LOCAL app.job_kind='run'; SET LOCAL app.job_id='{run_a}';"
                       f"SET LOCAL app.user_id='{user_a}'; SET LOCAL app.is_platform_admin='true';")
        wa.check("(SELECT count(*)=1 FROM orchestration.agent_runs)", "worker A assigned job")
        wb.check("NOT EXISTS(SELECT 1 FROM workspace.project_files)", "worker B cannot steal A's job")
        wb.query(f"SET LOCAL app.job_id='{run_b}';")
        wb.check("(SELECT count(*)=1 FROM orchestration.agent_runs)", "worker B independent assignment")
        wa.query(f"SET LOCAL app.job_id='{run_b}';")
        wa.check("NOT EXISTS(SELECT 1 FROM orchestration.agent_runs)", "forged context cannot steal B's job")
        a.query(f"BEGIN; SET LOCAL app.user_id='{user_a}';"
                f"SELECT app.assign_worker_job('run','{run_a}','accept_worker_b'); COMMIT;")
        wa.query(f"SET LOCAL app.job_id='{run_a}';")
        wa.check("NOT EXISTS(SELECT 1 FROM workspace.projects)", "reassignment revokes old worker immediately")
        wb.query(f"SET LOCAL app.job_id='{run_a}';")
        wb.check("(SELECT count(*)=1 FROM orchestration.agent_runs)", "reassignment authorizes new worker")
        wa.query("ROLLBACK;")
        wb.query("COMMIT;")
        for conn in (wa, wb):
            conn.check("app.worker_job_id() IS NULL AND NOT EXISTS(SELECT 1 FROM workspace.projects)",
                       "job context cleared on pool return")
        auth = connect("site_studio_auth")
        auth.check("EXISTS(SELECT 1 FROM app.auth_lookup('member_a@example.test'))", "separate authentication connection")
        if len({c.pid for c in connections}) != 5:
            raise RuntimeError("Connections did not use five distinct database backends")
        print("PASS: five simultaneous authenticated TCP connections; identity, pool reuse and worker isolation")
    finally:
        for conn in connections:
            conn.close()


def upgrade_test(container, logs):
    # Fresh 0007 database with live project data, then apply only 0008.
    run("docker", "exec", "-i", container, "psql", "-X", "-U", "acceptance_owner", "-d",
        "acceptance", "-v", "ON_ERROR_STOP=1", sql="CREATE DATABASE upgrade;")

    def upgrade_admin(sql):
        return run("docker", "exec", "-i", container, "psql", "-X", "-qAt",
                   "-U", "acceptance_owner", "-d", "upgrade", "-v", "ON_ERROR_STOP=1", sql=sql)

    apply_sql_files(
        container,
        sorted((DB / "migrations").glob("000[1-7]_*.sql")),
        logs,
        database="upgrade",
        log_prefix="upgrade-",
    )
    upgrade_admin("""
      BEGIN;
      SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
      SET app.is_platform_admin = 'true';
      INSERT INTO workspace.users (id,email,full_name,password_hash,is_active)
        VALUES ('aaaaaaaa-0002-0000-0000-000000000002','upgrade@example.test','Upgrade','hash',true);
      INSERT INTO workspace.workspaces (id,name,owner_id)
        VALUES ('aaaaaaaa-1000-0000-0000-000000000001','Upgrade WS',
                'aaaaaaaa-0002-0000-0000-000000000002');
      INSERT INTO workspace.workspace_members (workspace_id,user_id,role)
        VALUES ('aaaaaaaa-1000-0000-0000-000000000001',
                'aaaaaaaa-0002-0000-0000-000000000002','owner');
      SET app.is_platform_admin = 'false';
      INSERT INTO workspace.projects (id,workspace_id,created_by,name)
        VALUES ('aaaaaaaa-2000-0000-0000-000000000001',
                'aaaaaaaa-1000-0000-0000-000000000001',
                'aaaaaaaa-0002-0000-0000-000000000002','Upgrade Project');
      COMMIT;
    """)
    apply_sql_files(
        container,
        [DB / "migrations" / "0008_application_databases.sql"],
        logs,
        database="upgrade",
        log_prefix="upgrade-",
    )
    upgrade_admin(r"""
      DO $$
      BEGIN
        IF NOT EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_schema = 'build' AND table_name = 'builds'
               AND column_name = 'sandbox_id')
           OR NOT EXISTS (SELECT 1 FROM pg_tables
             WHERE schemaname = 'workspace' AND tablename = 'application_databases')
           OR (SELECT count(*) FROM workspace.projects
                WHERE id = 'aaaaaaaa-2000-0000-0000-000000000001') <> 1
           OR (SELECT count(*) FROM workspace.application_databases) <> 0
           OR NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'site_studio_app_provisioner'
                AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolbypassrls) THEN
          RAISE EXCEPTION '0007 to 0008 upgrade check failed';
        END IF;
      END $$;
      SET ROLE site_studio_app_provisioner;
      SET app.user_id = 'aaaaaaaa-0002-0000-0000-000000000002';
      INSERT INTO workspace.application_databases
        (project_id, database_name, role_name, secret_ref, status)
        VALUES ('aaaaaaaa-2000-0000-0000-000000000001', 'upgrade_app',
                'upgrade_app_role', 'secret/store/upgrade', 'pending');
      RESET ROLE;
      DO $$
      BEGIN
        IF (SELECT count(*) FROM workspace.application_databases
             WHERE project_id = 'aaaaaaaa-2000-0000-0000-000000000001') <> 1 THEN
          RAISE EXCEPTION 'upgrade association check failed';
        END IF;
      END $$;
      \echo PASS: 0007 to 0008 upgrade preserves project data and accepts provisioning
    """)
    print("PASS: 0007 to 0008 upgrade with existing project data")


def main():
    verify_preserved_files()
    container = "sitestudio-final-" + secrets.token_hex(4)
    log_root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
    log_root = log_root / "Temp" / "opencode" if os.name == "nt" else log_root
    logs = Path(tempfile.mkdtemp(prefix="phase5-", dir=log_root))
    started = False
    try:
        run("docker", "run", "-d", "--name", container, "-e", "POSTGRES_USER=acceptance_owner",
            "-e", f"POSTGRES_PASSWORD={secrets.token_urlsafe(32)}",
            "-e", "POSTGRES_DB=acceptance", "postgres:16")
        started = True
        # Bounded startup readiness only; failed tests are never retried.
        for _ in range(60):
            ready = subprocess.run(["docker", "exec", container, "pg_isready", "-h", "127.0.0.1",
                                    "-U", "acceptance_owner", "-d", "acceptance"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if ready.returncode == 0:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("PG16 did not become ready in 15 seconds")
        run("docker", "cp", str(DB), f"{container}:/acceptance")

        def admin(sql):
            return run("docker", "exec", "-i", container, "psql", "-X", "-qAt",
                       "-U", "acceptance_owner", "-d", "acceptance", "-v", "ON_ERROR_STOP=1", sql=sql)

        version = admin("SHOW server_version;")
        if not version.startswith("16."):
            raise RuntimeError("Expected PostgreSQL 16, got " + version)
        print("PostgreSQL " + version)
        apply_sql_files(
            container,
            sorted((DB / "migrations").glob("*.sql")) + sorted((DB / "tests").glob("*_test.sql")),
            logs,
        )
        connection_tests(container, admin)
        upgrade_test(container, logs)
        print("ALL DATABASE ACCEPTANCE TESTS PASSED; logs: " + str(logs))
    finally:
        if started:
            run("docker", "rm", "-f", container)
            print("Disposable PG16 container removed")


if __name__ == "__main__":
    main()
