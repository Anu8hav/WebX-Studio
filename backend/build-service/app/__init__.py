"""Site Studio Build Service (port 8002).

Self-contained FastAPI service that verifies and builds generated candidates
inside disposable Daytona sandboxes. Mirrors the BuildRequest / BuildResult
contracts in AI_Web/app/adapters/models.py so HttpBuildServiceClient can call
this service as a drop-in HTTP provider.
"""

__all__ = ["main"]
