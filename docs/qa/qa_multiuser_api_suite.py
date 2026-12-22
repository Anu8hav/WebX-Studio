"""QA Multi-User API, Isolation & Exploratory Latency Suite (disposable PG16).

Runs against d6c5919 workspace-service with migrations 0001-0011.
Zero secrets printed; container removed in finally.
"""
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

WS_DIR = Path(r"C:\webXstudio\Site-Studio-qa-final-be\backend\workspace-service")
DB_DIR = Path(r"C:\webXstudio\Site-Studio-qa-final-be\backend\db")
sys.path.insert(0, str(WS_DIR))
sys.path.insert(0, str(DB_DIR / "tests"))

import psycopg  # noqa: E402
import run_acceptance as acceptance  # noqa: E402


def wait_ready(container):
    for _ in range(80):
        r = subprocess.run(
            ["docker", "exec", container, "pg_isready", "-h", "127.0.0.1",
             "-U", "acceptance_owner", "-d", "acceptance"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if r.returncode == 0:
            return
        time.sleep(0.25)
    raise RuntimeError("PG16 container did not become ready")


def main():
    owner_pw = secrets.token_urlsafe(24)
    runtime_pw = secrets.token_urlsafe(24)
    auth_pw = secrets.token_urlsafe(24)
    jwt_secret = secrets.token_urlsafe(48)
    internal_key = secrets.token_urlsafe(32)
    container = "sitestudio-qa-mu-" + secrets.token_hex(4)
    logs = Path(tempfile.mkdtemp(prefix="qa-mu-"))
    started = False
    passed = 0
    failed = 0

    def check(label, ok, detail=""):
        nonlocal passed, failed
        if ok:
            passed += 1
            print(f"PASS: {label}" + (f" ({detail})" if detail else ""))
        else:
            failed += 1
            print(f"FAIL: {label}" + (f" ({detail})" if detail else ""))

    try:
        acceptance.run(
            "docker", "run", "-d", "--name", container, "-p", "127.0.0.1::5432",
            "-e", "POSTGRES_USER=acceptance_owner",
            "-e", f"POSTGRES_PASSWORD={owner_pw}",
            "-e", "POSTGRES_DB=acceptance", "postgres:16",
        )
        started = True
        wait_ready(container)
        port = acceptance.run("docker", "port", container, "5432/tcp").strip().splitlines()[-1].rsplit(":", 1)[1]
        acceptance.run("docker", "cp", str(DB_DIR) + "/.", f"{container}:/acceptance")
        migrations = sorted((DB_DIR / "migrations").glob("*.sql"))
        acceptance.apply_sql_files(container, migrations, logs)
        acceptance.run(
            "docker", "exec", "-i", container, "psql", "-X", "-U", "acceptance_owner",
            "-d", "acceptance", "-v", "ON_ERROR_STOP=1",
            sql=f"ALTER ROLE site_studio_runtime PASSWORD '{runtime_pw}'; "
                f"ALTER ROLE site_studio_auth PASSWORD '{auth_pw}';",
        )

        os.environ["RUNTIME_DATABASE_DSN"] = f"postgresql://site_studio_runtime:{runtime_pw}@127.0.0.1:{port}/acceptance"
        os.environ["AUTH_DATABASE_DSN"] = f"postgresql://site_studio_auth:{auth_pw}@127.0.0.1:{port}/acceptance"
        os.environ["SESSION_SECRET"] = jwt_secret
        os.environ["INTERNAL_SERVICE_KEY"] = internal_key
        os.environ["CORS_ORIGINS"] = "http://localhost:3000"

        from fastapi.testclient import TestClient
        from app.main import app

        client = TestClient(app)

        # Synthetic disposable test identities (never logged with passwords/tokens)
        pw_a = secrets.token_urlsafe(18)
        pw_b = secrets.token_urlsafe(18)
        email_a = f"qa_user_a_{secrets.token_hex(4)}@example.test"
        email_b = f"qa_user_b_{secrets.token_hex(4)}@example.test"

        # 1. Auth lifecycle
        ra = client.post("/auth/register", json={"email": email_a, "password": pw_a, "full_name": "QA User A"})
        check("Register User A", ra.status_code in (200, 201), f"HTTP {ra.status_code}")
        rb = client.post("/auth/register", json={"email": email_b, "password": pw_b, "full_name": "QA User B"})
        check("Register User B", rb.status_code in (200, 201), f"HTTP {rb.status_code}")
        dup = client.post("/auth/register", json={"email": email_a, "password": pw_a, "full_name": "Dup"})
        check("Duplicate register rejected", dup.status_code in (400, 409, 422), f"HTTP {dup.status_code}")
        bad_email = client.post("/auth/register", json={"email": "not-an-email", "password": pw_a})
        check("Invalid email rejected", bad_email.status_code == 422, f"HTTP {bad_email.status_code}")
        miss_fields = client.post("/auth/login", json={})
        check("Missing login fields -> 422", miss_fields.status_code == 422, f"HTTP {miss_fields.status_code}")
        bad_pw = client.post("/auth/login", json={"email": email_a, "password": "wrong-password-xyz"})
        check("Invalid password -> 401", bad_pw.status_code == 401, f"HTTP {bad_pw.status_code}")

        la = client.post("/auth/login", json={"email": email_a, "password": pw_a})
        lb = client.post("/auth/login", json={"email": email_b, "password": pw_b})
        check("Login User A", la.status_code == 200 and "access_token" in la.json(), f"HTTP {la.status_code}")
        check("Login User B", lb.status_code == 200 and "access_token" in lb.json(), f"HTTP {lb.status_code}")
        hdr_a = {"Authorization": f"Bearer {la.json()['access_token']}"}
        hdr_b = {"Authorization": f"Bearer {lb.json()['access_token']}"}

        check("User A /auth/me", client.get("/auth/me", headers=hdr_a).status_code == 200)
        check("Guest /auth/me -> 401", client.get("/auth/me").status_code == 401)
        check("Invalid token /auth/me -> 401", client.get("/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401)

        # 2. Workspace + Project CRUD + Idempotency-Key
        wsa = client.post("/workspaces", json={"name": "WS A"}, headers=hdr_a)
        wsb = client.post("/workspaces", json={"name": "WS B"}, headers=hdr_b)
        check("Create WS A", wsa.status_code in (200, 201), f"HTTP {wsa.status_code}")
        check("Create WS B", wsb.status_code in (200, 201), f"HTTP {wsb.status_code}")
        ws_a_id = wsa.json()["id"]
        ws_b_id = wsb.json()["id"]

        idem_key = secrets.token_hex(16)
        pa1 = client.post("/projects", json={"workspace_id": ws_a_id, "name": "Proj A", "description": "QA A"}, headers={**hdr_a, "Idempotency-Key": idem_key})
        pa2 = client.post("/projects", json={"workspace_id": ws_a_id, "name": "Proj A", "description": "QA A"}, headers={**hdr_a, "Idempotency-Key": idem_key})
        check("Create Project A", pa1.status_code in (200, 201), f"HTTP {pa1.status_code}")
        check("Idempotent replay returns same project", pa2.status_code in (200, 201) and pa2.json()["id"] == pa1.json()["id"], f"HTTP {pa2.status_code}")
        proj_a_id = pa1.json()["id"]

        pb1 = client.post("/projects", json={"workspace_id": ws_b_id, "name": "Proj B", "description": "QA B"}, headers={**hdr_b, "Idempotency-Key": secrets.token_hex(16)})
        check("Create Project B", pb1.status_code in (200, 201), f"HTTP {pb1.status_code}")
        proj_b_id = pb1.json()["id"]

        check("User A GET own project", client.get(f"/projects/{proj_a_id}", headers=hdr_a).status_code == 200)
        up = client.patch(f"/projects/{proj_a_id}", json={"name": "Proj A Updated"}, headers=hdr_a)
        check("User A PATCH own project", up.status_code == 200 and up.json()["name"] == "Proj A Updated", f"HTTP {up.status_code}")

        # 3. Cross-user isolation (A <-> B)
        check("B cannot GET A's project", client.get(f"/projects/{proj_a_id}", headers=hdr_b).status_code in (403, 404))
        check("B cannot PATCH A's project", client.patch(f"/projects/{proj_a_id}", json={"name": "Hacked"}, headers=hdr_b).status_code in (403, 404))
        check("B cannot archive A's project", client.post(f"/projects/{proj_a_id}/archive", headers=hdr_b).status_code in (403, 404))
        check("B cannot read A's source", client.get(f"/projects/{proj_a_id}/source", headers=hdr_b).status_code in (403, 404, 422))
        check("A cannot GET B's project", client.get(f"/projects/{proj_b_id}", headers=hdr_a).status_code in (403, 404))
        check("A cannot PATCH B's project", client.patch(f"/projects/{proj_b_id}", json={"name": "Hacked"}, headers=hdr_a).status_code in (403, 404))

        # 4. Archive + Reopen
        arch = client.post(f"/projects/{proj_a_id}/archive", headers=hdr_a)
        check("User A archive own project", arch.status_code == 200, f"HTTP {arch.status_code}")
        reop = client.post(f"/projects/{proj_a_id}/reopen", headers=hdr_a)
        check("User A reopen own project", reop.status_code == 200, f"HTTP {reop.status_code}")

        # 5. Exploratory local latency (20 sequential GET /projects/{id})
        timings_ms = []
        for _ in range(20):
            t0 = time.perf_counter()
            r = client.get(f"/projects/{proj_a_id}", headers=hdr_a)
            timings_ms.append((time.perf_counter() - t0) * 1000.0)
            assert r.status_code == 200
        timings_ms.sort()
        print(f"PERF_EXPLORATORY (20 local GET /projects/{{id}}): min={timings_ms[0]:.1f}ms, median={timings_ms[9]:.1f}ms, 19th={timings_ms[18]:.1f}ms, max={timings_ms[19]:.1f}ms")

        # 6. Logout
        lo = client.post("/auth/logout", headers=hdr_a)
        check("User A logout", lo.status_code == 200, f"HTTP {lo.status_code}")

        print(f"SUMMARY: passed={passed}, failed={failed}")
        if failed:
            sys.exit(1)
    finally:
        if started:
            subprocess.run(["docker", "rm", "-f", container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print("Disposable QA multi-user PG16 container removed")


if __name__ == "__main__":
    main()
