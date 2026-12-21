import pytest

from app.b03_service import DeterministicAgentAdapter, _mime_type, _safe_path


@pytest.mark.parametrize(
    "path",
    ["../escape.py", "a/./b.py", "a//b.py", "/abs.py", "C:\\win.py", "a\\b.py", ".env", "node_modules/vue/a.js", ""],
)
def test_unsafe_source_paths_rejected(path):
    with pytest.raises(ValueError):
        _safe_path(path)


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
