"""Typed adapter boundaries for Workspace persistence, Build/Preview providers, and redacted tracing."""

from app.adapters.build_provider import (
    BuildProvider,
    DaytonaBuildProvider,
    HttpBuildServiceClient,
    StaticBuildProvider,
    create_build_provider,
)
from app.adapters.models import (
    BuildDiagnostic,
    BuildProviderError,
    BuildRequest,
    BuildResult,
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
from app.adapters.persistence import (
    LocalPersistenceAdapter,
    PersistenceAdapter,
    RemoteWorkspaceClient,
    create_persistence_adapter,
)
from app.adapters.tracing import RedactedTracer, redact_text

__all__ = [
    "BuildDiagnostic",
    "BuildProvider",
    "BuildProviderError",
    "BuildRequest",
    "BuildResult",
    "CandidateSnapshotPayload",
    "CommitRevisionRequest",
    "CommitRevisionResult",
    "DaytonaBuildProvider",
    "FileManifestEntry",
    "HttpBuildServiceClient",
    "LocalPersistenceAdapter",
    "PersistenceAdapter",
    "PersistenceError",
    "ProjectFileContent",
    "ProjectManifest",
    "RedactedTracer",
    "RemoteWorkspaceClient",
    "RevisionConflictError",
    "StaticBuildProvider",
    "compute_source_hash",
    "create_build_provider",
    "create_persistence_adapter",
    "redact_text",
]
