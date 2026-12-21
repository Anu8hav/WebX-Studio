"""HTTP request validation for the Build Service.

Enforces request size, file count, individual file size, safe relative paths,
duplicate paths and source-hash binding before any sandbox is created.
"""

from __future__ import annotations

from fastapi import HTTPException, status

from app.models import BuildRequest, compute_source_hash
from app.policy import validate_candidate_paths


class BuildRejected(Exception):
    """A build was rejected by policy; the endpoint returns a failed BuildResult."""

    def __init__(self, failure_category: str, detail: str):
        super().__init__(detail)
        self.failure_category = failure_category
        self.detail = detail


def enforce_request_size(content_length: int | None, max_request_bytes: int) -> None:
    if content_length is not None and content_length > max_request_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Request too large",
        )


def validate_source_files(
    files: list[dict[str, str]],
    max_files: int,
    max_file_bytes: int,
    source_hash: str,
) -> list[dict[str, str]]:
    """Validate file count, sizes, paths, duplicates and source hash.

    Returns the validated file list. Raises BuildRejected("policy_failure") for
    policy problems (unsafe path, duplicate, oversize file, hash mismatch).
    """
    if not isinstance(files, list):
        raise BuildRejected("policy_failure", "files must be a list")
    if len(files) == 0:
        raise BuildRejected("policy_failure", "No project files supplied")
    if len(files) > max_files:
        raise BuildRejected("policy_failure", f"Too many files: {len(files)} > {max_files}")

    paths: list[str] = []
    for file in files:
        if not isinstance(file, dict) or "path" not in file or "content" not in file:
            raise BuildRejected("policy_failure", "Each file must have path and content")
        content = file["content"]
        if not isinstance(content, str):
            raise BuildRejected(
                "policy_failure", f"File content must be text: {file.get('path')}"
            )
        if len(content.encode("utf-8")) > max_file_bytes:
            raise BuildRejected("policy_failure", f"File too large: {file.get('path')}")
        paths.append(file["path"])

    try:
        validate_candidate_paths(paths)
    except ValueError as exc:
        raise BuildRejected("policy_failure", str(exc)) from None

    actual_hash = compute_source_hash(files)
    if actual_hash != source_hash:
        raise BuildRejected("policy_failure", "Source hash mismatch")

    return files


def build_request_from_payload(payload: dict) -> BuildRequest:
    try:
        return BuildRequest.model_validate(payload)
    except Exception as exc:  # pydantic ValidationError or value error
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid build request") from exc
