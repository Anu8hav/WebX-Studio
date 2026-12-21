from pathlib import Path

import pytest

from source_fixture_b02 import (
    TASK_APP_FILES,
    build_source_tree,
    hash_tree,
    is_exportable,
    normalize_relative,
)


@pytest.mark.parametrize(
    "path",
    ["../escape.js", "a/./b.js", "/abs.js", "C:\\win.js", "a\\b.js", "a//b.js", ""],
)
def test_unsafe_paths_rejected(path):
    with pytest.raises(ValueError):
        normalize_relative(path)


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".git/config",
        "frontend/node_modules/vue/package.json",
        "backend/__pycache__/main.pyc",
        "frontend/dist/old.js",
        "backend/app/local_secret.py",
    ],
)
def test_secrets_dependencies_and_caches_excluded(path):
    assert is_exportable(path) is False


def test_empty_file_and_unicode_are_exportable(tmp_path):
    build_source_tree(tmp_path)
    hashes = hash_tree(tmp_path)
    assert hashes["frontend/.gitkeep"] == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert hashes["README.md"] != hashes[".env.example"]
    assert "Café" in (tmp_path / "README.md").read_text(encoding="utf-8")
    assert len(hashes) == len(TASK_APP_FILES)
