"""Agent-compatible file read contracts and source-hash semantics."""
import hashlib
import json
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

MAX_MANIFEST_FILES = 1000
MAX_BATCH_PATHS = 25
MAX_PATH_LENGTH = 240
MAX_BATCH_REQUEST_BYTES = 64 * 1024
MAX_BATCH_RESPONSE_BYTES = 400_000


class FileManifestEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=MAX_PATH_LENGTH)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(ge=0)
    language: str = "text"
    summary: str = ""
    symbols: list[str] = Field(default_factory=list)


class ProjectManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    revision_id: UUID
    files: list[FileManifestEntry] = Field(default_factory=list)
    active_file: str | None = None
    source_hash: str = ""


class ProjectFileContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=MAX_PATH_LENGTH)
    content: str
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class BatchFilesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision_id: UUID
    paths: list[Annotated[str, Field(min_length=1, max_length=MAX_PATH_LENGTH)]] = Field(
        min_length=1, max_length=MAX_BATCH_PATHS
    )


def _canonical_source_hash(canonical: list[dict[str, Any]]) -> str:
    blob = json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def compute_source_hash(files: list[dict[str, Any]]) -> str:
    """Mirror AI_Web/app/adapters/models.py::compute_source_hash exactly."""
    canonical = [
        {
            "path": str(item.get("path", "")).strip(),
            "content_hash": hashlib.sha256(str(item.get("content", "")).encode("utf-8")).hexdigest(),
        }
        for item in sorted(files, key=lambda entry: str(entry.get("path", "")).strip())
    ]
    return _canonical_source_hash(canonical)


def compute_source_hash_from_entries(entries: list[dict[str, Any]]) -> str:
    """Apply the Agent DTO algorithm to already-hashed snapshot entries."""
    canonical = [
        {"path": str(item["path"]).strip(), "content_hash": str(item["sha256"])}
        for item in sorted(entries, key=lambda entry: str(entry["path"]).strip())
    ]
    return _canonical_source_hash(canonical)
