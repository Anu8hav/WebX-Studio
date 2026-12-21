import inspect

import pytest

from app.b03_service import (
    DeterministicAgentAdapter,
    _mime_type,
    _safe_path,
    _validate_manifest,
    _validate_paths,
    append_message,
)


@pytest.mark.parametrize(
    "path",
    [
        "../escape.py", "a/./b.py", "a//b.py", "/abs.py", "C:\\win.py", "C:/win.py",
        "C:relative.py", "a\\b.py", "//server/share/f.py", "a/../b.py", ".env",
        "node_modules/vue/a.js", "",
    ],
)
def test_unsafe_source_paths_rejected(path):
    with pytest.raises(ValueError):
        _safe_path(path)


def test_conflicting_paths_rejected():
    with pytest.raises(ValueError, match="conflicting"):
        _validate_paths(["a.txt", "a.txt/b.py"])
    with pytest.raises(ValueError, match="conflicting"):
        _validate_paths(["A.txt", "a.txt"])


def test_manifest_shape_and_hash_validation():
    digest = "0" * 64
    assert _validate_manifest([{"path": "a.py", "revision": 1, "sha256": digest}]) == [
        {"path": "a.py", "revision": 1, "sha256": digest}
    ]
    for manifest in (
        [{"path": "a.py", "revision": 1}],
        [{"path": "a.py", "revision": 1, "sha256": "xyz"}],
        [{"path": "a", "revision": 1, "sha256": digest},
         {"path": "A/b", "revision": 1, "sha256": digest}],
    ):
        with pytest.raises(ValueError):
            _validate_manifest(manifest)


def test_message_api_does_not_accept_client_role():
    assert list(inspect.signature(append_message).parameters) == [
        "user_id", "project_id", "content", "dsn"
    ]


def test_mime_types():
    assert _mime_type("a.py") == "text/x-python"
    assert _mime_type("a.vue") == "text/plain"
    assert _mime_type("a.unknown") == "text/plain"


def test_deterministic_adapter_validates_payload():
    adapter = DeterministicAgentAdapter()
    with pytest.raises(ValueError):
        adapter.restore({"project_id": "p"})
    result = adapter.restore({
        "project_id": "p",
        "snapshot_id": "s",
        "source_revision": 1,
        "files": {"a.py": "x"},
        "conversation": [{"role": "user"}],
        "approved_plan": {"revision": 2},
    })
    assert result == {
        "adapter": "deterministic",
        "project_id": "p",
        "snapshot_id": "s",
        "file_count": 1,
        "message_count": 1,
        "plan_revision": 2,
    }
