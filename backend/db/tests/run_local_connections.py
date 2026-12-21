from pathlib import Path
import getpass
import os
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_acceptance as acceptance

DB_NAME = "site_studio_qa_local_20261221"
PSQL = r"C:\Program Files\PostgreSQL\19\bin\psql.exe"

password = getpass.getpass("PostgreSQL postgres password: ")
env = os.environ.copy()
env["PGPASSWORD"] = password

def admin(sql):
    result = subprocess.run(
        [PSQL, "-X", "-qAt", "-h", "127.0.0.1", "-p", "5432",
         "-U", "postgres", "-d", DB_NAME, "-v", "ON_ERROR_STOP=1"],
        input=sql, text=True, encoding="utf-8",
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env
    )
    if result.returncode:
        raise RuntimeError(result.stdout)
    return result.stdout.strip()

class LocalConnection:
    def __init__(self, unused, role, role_password):
        connection_env = os.environ.copy()
        connection_env["PGPASSWORD"] = role_password
        self.process = subprocess.Popen(
            [PSQL, "-X", "-qAt", "-h", "127.0.0.1", "-p", "5432",
             "-U", role, "-d", DB_NAME, "-v", "ON_ERROR_STOP=1"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            bufsize=1, env=connection_env
        )
        self.role = role
        self.pid = self.query("SELECT pg_backend_pid();")[0]
        self.check(
            f"session_user = '{role}' AND current_user = '{role}'",
            "actual restricted login"
        )

    def query(self, sql):
        import secrets
        marker = "done_" + secrets.token_hex(8)
        self.process.stdin.write(sql + f"\n\\echo {marker}\n")
        self.process.stdin.flush()
        lines = []
        for line in self.process.stdout:
            line = line.strip()
            if line == marker:
                return lines
            lines.append(line)
        raise RuntimeError(
            f"{self.role}: connection failed: " + "\n".join(lines)
        )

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

try:
    acceptance.Connection = LocalConnection
    print("Running original five-connection security tests on PostgreSQL 19...")
    acceptance.connection_tests("local", admin)
    print("PASS: Docker-free concurrent connection tests")
except Exception as error:
    print("FAIL:", error)
    sys.exit(1)
finally:
    env.pop("PGPASSWORD", None)
