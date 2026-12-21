"""Persistence adapter boundary supporting explicit local and remote (Workspace Service) modes.

- `PERSISTENCE_MODE=local`: standalone SQLite + JSON batch checkpoints for local dev/tests.
- `PERSISTENCE_MODE=remote`: PostgreSQL via Workspace Service HTTP API (:8000).
  Remote mode NEVER silently falls back to local snapshots if the Workspace Service fails.
"""

from __future__ import annotations

import hashlib
import asyncio
from contextvars import ContextVar
from datetime import datetime, timezone
import re
from typing import Any, Protocol

import httpx

from app.adapters.models import (
    CandidateSnapshotPayload,
    CommitRevisionRequest,
    CommitRevisionResult,
    FileManifestEntry,
    PersistenceError,
    ProjectFileContent,
    ProjectManifest,
    RevisionConflictError,
    compute_source_hash,
)
from app.checkpoints import BatchCheckpointStore
from app.settings import Settings
from app.store import RunStore

_FASTAPI_ROUTE_RE = re.compile(r"@(?:app|router)\.(?:get|post|put|patch|delete)\([^\n)]+\)")
_EXPORT_RE = re.compile(r"export\s+(?:async\s+)?(?:function|const|interface|type|class)\s+[A-Za-z0-9_]+")
active_remote_run = ContextVar("active_remote_run", default=None)


def _detect_language(path: str) -> str:
    if path.endswith(".py"):
        return "python"
    if path.endswith(".vue"):
        return "vue"
    if path.endswith(".ts"):
        return "typescript"
    if path.endswith(".js"):
        return "javascript"
    if path.endswith(".html"):
        return "html"
    if path.endswith(".json"):
        return "json"
    if path.endswith(".md"):
        return "markdown"
    return "text"


def _extract_symbols(path: str, content: str) -> list[str]:
    if path.endswith(".py"):
        return _FASTAPI_ROUTE_RE.findall(content)[:20]
    if path.endswith((".ts", ".js", ".vue")):
        return _EXPORT_RE.findall(content)[:20]
    return []


class PersistenceAdapter(Protocol):
    mode: str

    async def get_project_manifest(
        self,
        project_id: str,
        revision_id: str,
        active_file: str | None = None,
    ) -> ProjectManifest: ...

    async def get_files(
        self,
        project_id: str,
        revision_id: str,
        paths: list[str],
    ) -> list[ProjectFileContent]: ...

    async def save_candidate_snapshot(
        self,
        payload: CandidateSnapshotPayload,
    ) -> str: ...

    async def commit_revision(
        self,
        request: CommitRevisionRequest,
    ) -> CommitRevisionResult: ...

    async def healthcheck(self) -> dict[str, Any]: ...


class LocalPersistenceAdapter:
    """Standalone persistence adapter wrapping existing SQLite RunStore & BatchCheckpointStore."""

    mode = "local"

    def __init__(self, run_store: RunStore, checkpoint_store: BatchCheckpointStore) -> None:
        self.run_store = run_store
        self.checkpoint_store = checkpoint_store

    def _find_latest_files(self, project_id: str, revision_id: str) -> list[dict[str, str]]:
        # Check exact run checkpoint matching revision_id first, then latest approved/review run for project.
        ckpt = self.checkpoint_store.load(revision_id)
        if ckpt and isinstance(ckpt.get("files"), dict):
            return sorted(
                [{"path": str(k), "content": str(v)} for k, v in ckpt["files"].items()],
                key=lambda item: item["path"],
            )
        for summary in self.run_store.list_runs(limit=50):
            if summary.get("project_id") != project_id:
                continue
            run = self.run_store.get_run(summary["run_id"])
            if run and (run.get("state") or {}).get("candidate"):
                return list(run["state"]["candidate"])
        return []

    async def get_project_manifest(
        self,
        project_id: str,
        revision_id: str,
        active_file: str | None = None,
    ) -> ProjectManifest:
        files = self._find_latest_files(project_id, revision_id)
        entries = [
            FileManifestEntry(
                path=f["path"],
                content_hash=hashlib.sha256(f["content"].encode("utf-8")).hexdigest(),
                size_bytes=len(f["content"].encode("utf-8")),
                language=_detect_language(f["path"]),
                symbols=_extract_symbols(f["path"], f["content"]),
            )
            for f in files
        ]
        return ProjectManifest(
            project_id=project_id,
            revision_id=revision_id,
            files=entries,
            active_file=active_file,
            source_hash=compute_source_hash(files) if files else "",
        )

    async def get_files(
        self,
        project_id: str,
        revision_id: str,
        paths: list[str],
    ) -> list[ProjectFileContent]:
        target_set = set(paths)
        all_files = self._find_latest_files(project_id, revision_id)
        return [
            ProjectFileContent(
                path=f["path"],
                content=f["content"],
                content_hash=hashlib.sha256(f["content"].encode("utf-8")).hexdigest(),
            )
            for f in all_files
            if f["path"] in target_set
        ]

    async def save_candidate_snapshot(self, payload: CandidateSnapshotPayload) -> str:
        self.checkpoint_store.record_batch(
            payload.run_id,
            "verified_candidate",
            payload.files,
            {
                "provider": "local_snapshot",
                "model": "candidate",
                "summary": f"source_hash={payload.source_hash[:12]}",
            },
        )
        self.checkpoint_store.mark_status(payload.run_id, "awaiting_review", None)
        return f"local:{payload.run_id}:{payload.source_hash[:12]}"

    async def commit_revision(self, request: CommitRevisionRequest) -> CommitRevisionResult:
        return CommitRevisionResult(
            project_id=request.project_id,
            revision_id=f"rev-{request.source_hash[:12]}",
            source_hash=request.source_hash,
            committed=True,
        )

    async def healthcheck(self) -> dict[str, Any]:
        return {"mode": "local", "status": "ok"}


class WorkspaceUnavailable(PersistenceError):
    pass


class BatchTooLarge(PersistenceError):
    pass


class RemoteWorkspaceClient:
    """Typed HTTP client for the authoritative Workspace Service (PostgreSQL, default :8000).

    IMPORTANT: Raises PersistenceError / RevisionConflictError on any remote failure.
    Never silently falls back to local SQLite or local snapshots.
    Endpoint paths are provisional defaults documented in docs/SERVICE_INTEGRATION_CONTRACT.md
    and should be aligned with the Workspace team before enabling PERSISTENCE_MODE=remote.
    """

    mode = "remote"

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.workspace_service_url.rstrip("/")
        self.internal_token = settings.internal_service_token
        # Capabilities are deliberately absent from RunStore, state and checkpoints.
        self._credentials: dict[str, dict] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self.timeout = httpx.Timeout(
            timeout=settings.http_read_timeout_seconds,
            connect=settings.http_connect_timeout_seconds,
        )
        if not self.base_url:
            raise PersistenceError(
                "WORKSPACE_SERVICE_URL is required when PERSISTENCE_MODE=remote"
            )

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.internal_token:
            headers["X-Internal-Service-Key"] = self.internal_token
        return headers

    async def bind_run(self, run_id: str, project_id: str, base_revision: str, proof: str) -> dict:
        data = await self._request("POST", f"/internal/runs/{run_id}/state",
                                   json={"run_authorization_grant": proof})
        if data.get("project_id") != project_id or data.get("base_revision") != base_revision:
            raise PersistenceError("Workspace assignment binding mismatch")
        self._credentials[run_id] = {"proof": proof, "project_id": project_id, "base_revision": base_revision}
        self._locks.setdefault(run_id, asyncio.Lock())
        return data

    def _run_for(self, project_id, revision_id=None, run_id=None):
        selected = run_id or active_remote_run.get()
        credential = self._credentials.get(selected)
        if credential is None or credential["project_id"] != project_id or (
            revision_id is not None and credential["base_revision"] != revision_id
        ):
            raise PersistenceError("Authorized in-memory Workspace assignment required")
        return selected

    async def _delegation(self, run_id):
        async with self._locks[run_id]:
            credential = self._credentials[run_id]
            if credential.get("token") and credential["expires"] > datetime.now(timezone.utc).timestamp() + 15:
                return credential["token"]
            renewal = bool(credential.get("refresh"))
            payload = {"run_id": run_id, "scope": "project.files.read project.candidates.write"}
            payload["refresh_token" if renewal else "run_authorization_grant"] = (
                credential["refresh"] if renewal else credential["proof"])
            data = await self._request("POST", "/internal/delegations/" + ("renew" if renewal else "issue"), json=payload)
            if (data.get("run_id") != run_id or data.get("project_id") != credential["project_id"]
                    or data.get("base_revision") != credential["base_revision"]):
                raise PersistenceError("Workspace delegation binding mismatch")
            try:
                credential.update(token=data["token"], refresh=data["refresh_token"],
                                  expires=datetime.fromisoformat(data["expires_at"]).timestamp())
            except (KeyError, ValueError, TypeError):
                raise PersistenceError("Invalid Workspace delegation response") from None
            return credential["token"]

    async def run_state(self, run_id, status=None, *, candidate_id=None, source_hash=None):
        credential = self._credentials.get(run_id)
        if credential is None:
            raise PersistenceError("Authorized in-memory Workspace assignment required")
        result = await self._request("POST", f"/internal/runs/{run_id}/state", json={
            "run_authorization_grant": credential["proof"], "status": status,
            "candidate_id": candidate_id, "source_hash": source_hash})
        if status == "running":
            # A new generation phase has independently revalidated assignment.
            # Mint fresh delegation rather than carry credentials across human wait time.
            for key in ("token", "refresh", "expires"):
                credential.pop(key, None)
        return result

    async def approved_revision(self, run_id, candidate_id, source_hash):
        data = await self.run_state(run_id)
        for receipt in data.get("approvals", []):
            if (receipt["candidate_id"] == candidate_id and receipt["source_hash"] == source_hash
                    and receipt["base_revision"] == self._credentials[run_id]["base_revision"]):
                return receipt["revision_id"]
        raise PersistenceError("Authenticated Workspace user approval and commit required")

    async def verify_command(self, run_id, command_id, stop=None):
        if stop:
            body = {"stop_authorization": stop}
        else:
            proof = self._credentials.get(run_id, {}).get("proof")
            if not proof:
                raise PersistenceError("Assignment required")
            body = {"run_authorization_grant": proof}
        return await self._request("POST", f"/internal/runs/{run_id}/commands/{command_id}/verify", json=body)

    def forget_run(self, run_id):
        self._credentials.pop(run_id, None)
        self._locks.pop(run_id, None)

    async def _request(self, method: str, path: str, *, delegation_run=None, **kwargs: Any) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = self._headers()
        if delegation_run is not None:
            headers["X-Delegation"] = await self._delegation(delegation_run)
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = await client.request(
                    method, url, headers=headers, **kwargs
                )
        except httpx.TimeoutException as exc:
            raise WorkspaceUnavailable(
                f"Workspace Service timed out ({method} {path} @ {self.base_url})"
            ) from exc
        except httpx.RequestError as exc:
            raise WorkspaceUnavailable(
                f"Workspace Service unreachable ({type(exc).__name__} @ {self.base_url})"
            ) from exc

        if response.status_code >= 500:
            raise WorkspaceUnavailable("Workspace unavailable")
        if response.status_code == 413 and path.endswith("/files/batch"):
            raise BatchTooLarge("Workspace batch exceeds response limit")
        if response.status_code == 409:
            raise RevisionConflictError(
                "Workspace revision conflict (HTTP 409)"
            )
        if response.status_code >= 400:
            raise PersistenceError(
                f"Workspace Service returned HTTP {response.status_code} for {method} {path}"
            )
        try:
            data = response.json()
            if not isinstance(data, dict):
                raise PersistenceError(f"Workspace Service returned non-object JSON for {path}")
            return data
        except ValueError as exc:
            raise PersistenceError(f"Workspace Service returned invalid JSON for {path}") from exc

    async def get_project_manifest(
        self,
        project_id: str,
        revision_id: str,
        active_file: str | None = None,
    ) -> ProjectManifest:
        params: dict[str, str] = {"revision_id": revision_id, "metadata_only": "true"}
        if active_file:
            params["active_file"] = active_file
        data = await self._request("GET", f"/projects/{project_id}/files", params=params,
                                   delegation_run=self._run_for(project_id, revision_id))
        return ProjectManifest.model_validate(data)

    async def get_files(
        self,
        project_id: str,
        revision_id: str,
        paths: list[str],
    ) -> list[ProjectFileContent]:
        if not paths:
            return []
        try:
            data = await self._request(
                "POST",
                f"/projects/{project_id}/files/batch",
                json={"revision_id": revision_id, "paths": paths},
                delegation_run=self._run_for(project_id, revision_id),
            )
        except BatchTooLarge:
            if len(paths) <= 1:
                raise
            mid = len(paths) // 2
            return (await self.get_files(project_id,revision_id,paths[:mid])
                    + await self.get_files(project_id,revision_id,paths[mid:]))
        raw_files = data.get("files") or []
        return [ProjectFileContent.model_validate(item) for item in raw_files]

    async def save_candidate_snapshot(self, payload: CandidateSnapshotPayload) -> str:
        data = await self._request(
            "POST",
            f"/projects/{payload.project_id}/candidates",
            json=payload.model_dump(mode="json"),
            delegation_run=self._run_for(payload.project_id, payload.base_revision, payload.run_id),
        )
        candidate_id = str(data.get("candidate_id") or "")
        if not candidate_id:
            raise PersistenceError("Workspace Service did not return a candidate_id")
        return candidate_id

    async def commit_revision(self, request: CommitRevisionRequest) -> CommitRevisionResult:
        raise PersistenceError("Revision commits require an authenticated user at Workspace Service")

    async def healthcheck(self) -> dict[str, Any]:
        return await self._request("GET", "/health")


def create_persistence_adapter(
    settings: Settings,
    run_store: RunStore,
    checkpoint_store: BatchCheckpointStore,
) -> PersistenceAdapter:
    mode = (settings.persistence_mode or "local").strip().lower()
    if mode == "remote":
        return RemoteWorkspaceClient(settings)
    if mode == "local":
        return LocalPersistenceAdapter(run_store, checkpoint_store)
    raise PersistenceError(f"Unsupported PERSISTENCE_MODE: {mode!r} (expected 'local' or 'remote')")
