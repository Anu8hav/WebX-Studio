import os
import tempfile

os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(prefix="quicknotes-test-", suffix=".db")

from fastapi.testclient import TestClient
from app.main import app


def test_note_crud_and_validation():
    with TestClient(app) as client:
        assert client.get("/health").json()["mode"] == "deterministic-demo"
        assert client.post("/api/v1/notes", json={"title": " "}).status_code == 422
        note = client.post("/api/v1/notes", json={"title": "Demo note", "content": "Persist me"}).json()
        assert note["id"] > 0
        assert any(n["id"] == note["id"] for n in client.get("/api/v1/notes").json())
        assert client.put(f"/api/v1/notes/{note['id']}", json={"title": "Edited", "content": "Saved"}).json()["title"] == "Edited"
        assert client.delete(f"/api/v1/notes/{note['id']}").json()["deleted"]
        assert client.delete(f"/api/v1/notes/{note['id']}").status_code == 404
