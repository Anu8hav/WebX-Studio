"""Disposable-stack smoke only. Never starts generation or a sandbox."""
import secrets
import uuid
import httpx


def main():
    # Exercise the same frontend proxy used by the browser.
    with httpx.Client(base_url="http://frontend:3000/api/workspace", timeout=30) as client:
        def call(method, path, body=None, token=None, expected=200):
            headers = {"Authorization": "Bearer " + token} if token else {}
            if method == "POST" and path == "/projects":
                headers["Idempotency-Key"] = str(uuid.uuid4())
            response = client.request(method, path, json=body, headers=headers)
            assert response.status_code == expected, f"{method} {path}: HTTP {response.status_code}"
            return response.json()

        call("GET", "/ready")
        password = secrets.token_urlsafe(24)
        email = "mvp-" + uuid.uuid4().hex + "@example.test"
        call("POST", "/auth/register", {"email": email, "password": password})
        session = call("POST", "/auth/login", {"email": email, "password": password})
        token = session["access_token"]
        assert call("GET", "/auth/me", token=token)["id"] == session["user"]["id"]
        workspace = call("POST", "/workspaces", {"name": "Disposable MVP smoke"}, token)
        project = call("POST", "/projects", {"workspace_id": workspace["id"],
            "name": "MVP smoke", "framework": "vue-fastapi-postgres"}, token)
        assert project["snapshot_id"] and project["source_hash"]
        assert any(p["id"] == project["id"] for p in call("GET", "/projects", token=token))
        source = call("GET", "/projects/" + project["id"] + "/source", token=token)
        assert source["revision_id"] == project["snapshot_id"]
        assert source["source_hash"] == project["source_hash"]
        call("GET", "/projects/" + project["id"], expected=401)
        other = {"email": "mvp-" + uuid.uuid4().hex + "@example.test", "password": password}
        call("POST", "/auth/register", other)
        other_token = call("POST", "/auth/login", other)["access_token"]
        call("GET", "/projects/" + project["id"], token=other_token, expected=404)
        call("POST", "/auth/logout", token=token)
        call("GET", "/auth/me", token=token, expected=401)
        call("POST", "/auth/logout", token=other_token)
    print("PASS: frontend proxy, DB readiness, registration, login, workspace/project creation, source head, tenant denial, logout")
    print("No generation, model, Daytona, or revision approval request sent.")


if __name__ == "__main__":
    main()
