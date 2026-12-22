# Local MVP evidence — 2026-12-22

- Five Docker Compose services start: PostgreSQL 16, Workspace, AI, Build, frontend.
- PostgreSQL uses fresh tmpfs storage; migrations 0001–0011 applied successfully.
- Frontend production compilation, TypeScript and prerendering pass in Node 22 Docker.
- Final frontend ESLint passes without warnings; frontend diff whitespace check passes.
- Fixed runtime parameter Suspense boundaries and build-time Workspace proxy target.
- Smoke through the frontend proxy passes DB readiness, registration, login, session
  identity, workspace/project creation, source-head reopening, cross-tenant denial,
  anonymous denial and logout revocation. Smoke creates disposable test users only.
- AI health and authenticated integration health pass; AI reaches Workspace and Build.
- Existing Gemini/Hugging Face credentials are configured without printing values.
- Build's Daytona credential is configured; no provider request was sent.
- Local Ollama metadata responds and lists qwen2.5-coder:7b. Active Qwen provider is
  huggingface_gradio; this does not establish hosted provider inference readiness.
- Backend regression suites were not rerun. No model inference, generation dispatch,
  candidate approval, Daytona operation, persistent DB change, commit, push or Azure deployment.

Generation is configured at the service boundary; live model/build/preview execution
remains unverified and requires separate authorization. Browser interaction acceptance
is not claimed; API smoke uses the same frontend proxy as the UI.

Commands and VM preparation: [deploy/AZURE-MVP.md](../deploy/AZURE-MVP.md).
