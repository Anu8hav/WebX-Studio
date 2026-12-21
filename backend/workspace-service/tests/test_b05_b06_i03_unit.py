"""B05/B06/I03 unit tests: no database required."""
import hashlib

import jwt
import pytest
from fastapi import HTTPException
from pydantic_settings import BaseSettings

from app.config import Settings
from app.auth_service import (
    _clear_attempts,
    _failure_limit_reached,
    _password_matches,
    _record_failure,
    create_access_token,
    decode_access_token,
)
from app.b03_service import _safe_path, _validate_paths
from app.contracts import (
    CandidateSnapshotPayload,
    CommitRevisionRequest,
    CommitRevisionResult,
    compute_source_hash,
    compute_source_hash_from_entries,
)
from app.i03_service import _validate_candidate_files


def test_password_hashing_check():
    encoded = "x"  # not a real bcrypt hash; checkpw returns False safely
    assert _password_matches("pw", encoded) is False


def test_create_and_decode_session_token():
    settings = Settings(_env_file=None, session_secret="unit-test-secret",
                        session_ttl_seconds=60)
    user_id = "aaaaaaaa-0002-0000-0000-000000000002"
    token, jti, ttl = create_access_token(user_id, settings)
    assert isinstance(token, str) and token.count(".") == 2
    assert ttl == 60
    claims = decode_access_token(token, settings)
    assert claims["sub"] == user_id
    assert claims["jti"] == jti
    assert claims["iss"] == "site-studio-workspace"
    assert claims["aud"] == "site-studio-workspace"


def test_decode_rejects_tampered_token():
    settings = Settings(_env_file=None, session_secret="unit-test-secret")
    token, _, _ = create_access_token("aaaaaaaa-0002-0000-0000-000000000002", settings)
    header, payload, signature = token.split(".")
    tampered = f"{header}.{payload}.{'Z' * len(signature)}"
    with pytest.raises(Exception):
        decode_access_token(tampered, settings)


def test_decode_rejects_wrong_secret():
    good = Settings(_env_file=None, session_secret="secret-one")
    bad = Settings(_env_file=None, session_secret="secret-two")
    token, _, _ = create_access_token("aaaaaaaa-0002-0000-0000-000000000002", good)
    with pytest.raises(Exception):
        decode_access_token(token, bad)


def test_auth_failure_limiter_window():
    settings = Settings(_env_file=None, session_secret="x", auth_failure_limit=2,
                        auth_failure_window_seconds=60)
    key = "unit-key"
    assert _failure_limit_reached(key, settings) is False
    _record_failure(key, settings)
    _record_failure(key, settings)
    assert _failure_limit_reached(key, settings) is True
    _clear_attempts(key)
    assert _failure_limit_reached(key, settings) is False


def test_unsafe_and_duplicate_candidate_files_rejected():
    with pytest.raises(HTTPException):
        _validate_candidate_files([{"path": "../secret.txt", "content": "x"}])
    with pytest.raises(HTTPException):
        _validate_candidate_files([{"path": "a.txt", "content": "x"},
                                   {"path": "a.txt", "content": "y"}])
    with pytest.raises(HTTPException):
        _validate_candidate_files([{"path": "a.txt", "content": "x"} for _ in range(31)])
    big = {"path": "big.txt", "content": "x" * (600 * 1024)}
    with pytest.raises(HTTPException):
        _validate_candidate_files([big])
    assert len(_validate_candidate_files([{"path": "a.txt", "content": "café"}])) == 1


def test_unsafe_paths_still_rejected():
    for path in ["../escape.py", "C:/win.py", "//server/share/f.py", "", ".env"]:
        with pytest.raises(ValueError):
            _safe_path(path)


def test_source_hash_semantics():
    assert compute_source_hash([]) == compute_source_hash_from_entries([])
    assert compute_source_hash([]) == hashlib.sha256(b"[]").hexdigest()
    files = [{"path": "b.py", "content": "bb"}, {"path": "a.py", "content": "aa"}]
    entries = [{"path": e["path"],
                "sha256": hashlib.sha256(e["content"].encode()).hexdigest()}
               for e in files]
    h1 = compute_source_hash(files)
    h2 = compute_source_hash_from_entries(entries)
    assert h1 == h2
    # order independent
    assert compute_source_hash(list(reversed(files))) == h1


def test_contracts_round_trip():
    payload = CandidateSnapshotPayload(
        project_id="p", base_revision="r", run_id="x", source_hash="h",
        files=[{"path": "a.py", "content": "c"}],
    )
    assert payload.source_hash == "h"
    req = CommitRevisionRequest(
        project_id="p", expected_revision="r", candidate_id="c",
        run_id="x", source_hash="h", approved_by="reviewer",
    )
    assert req.approved_by == "reviewer"
    result = CommitRevisionResult(project_id="p", revision_id="r",
                                  source_hash="h", committed=True)
    assert result.committed is True
