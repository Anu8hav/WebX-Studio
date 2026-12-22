# Prepared commit inventories

Nothing staged or committed. Each list is exact for the preparation snapshot.
Private environments, demo credentials, signed preview capabilities, databases and source archives are excluded.

## primary: feat/backend-api

HEAD `15be786c368df1596972544701e96e7928439081`. 53 paths.

```text
 M .gitignore
 M backend/build-service/.env.example
 M backend/build-service/README.md
?? backend/build-service/app/lifecycle.py
 M backend/build-service/app/main.py
 M backend/build-service/app/models.py
?? backend/build-service/app/operations.py
 M backend/build-service/app/preview.py
 M backend/build-service/app/runtime_verification.py
 M backend/build-service/app/sandbox.py
 M backend/build-service/app/settings.py
 M backend/build-service/scripts/live_i06_contract_auth.py
 M backend/build-service/scripts/live_i06_verification.py
 M backend/build-service/tests/conftest.py
 M backend/build-service/tests/test_builds.py
 M backend/build-service/tests/test_contract.py
?? backend/build-service/tests/test_lifecycle.py
 M backend/build-service/tests/test_main.py
 M backend/build-service/tests/test_preview.py
?? backend/workspace-service/.dockerignore
?? backend/workspace-service/Dockerfile
 M backend/workspace-service/app/b06_service.py
 M backend/workspace-service/app/delegation_service.py
 M backend/workspace-service/app/integration_service.py
 M backend/workspace-service/app/main.py
?? backend/workspace-service/tests/test_project_archive.py
?? compose.azure.yaml
?? compose.yaml
?? deploy/AZURE-MVP.md
?? deploy/ai.Dockerfile
?? deploy/init-db.sh
?? deploy/prepare-deployment.py
?? deploy/prepare-mvp.py
?? deploy/smoke-mvp.py
?? deploy/verify-demo.py
?? docs/AI_GENERATION_HOTFIX.md
?? docs/AZURE_AGENT_PROVIDER.md
?? docs/DEMO_MODE.md
?? docs/DEPLOYMENT_COMMIT_INVENTORY.md
?? docs/GEMINI_AGENT_PROVIDER.md
?? docs/LOCAL_MVP_EVIDENCE.md
?? docs/PROJECT_ARCHIVE.md
?? frontend/.dockerignore
?? frontend/Dockerfile
 M frontend/next.config.ts
 M frontend/src/app/projects/[projectId]/plan/page.tsx
 M frontend/src/app/projects/[projectId]/workspace/page.tsx
 M frontend/src/app/projects/page.tsx
 M frontend/src/components/webx/SiteHeader.tsx
 M frontend/src/components/webx/WebxApp.tsx
?? frontend/src/components/webx/useWorkspace.ts
 M frontend/src/components/webx/webx-app.css
?? frontend/src/lib/api/workspace.ts
```

## ai: feat/ai-orchestration-final

HEAD `de9d739a3443ef114d26e70cd7f15ec7528229af`. 27 paths.

```text
?? .dockerignore
 M .env.example
 M .gitignore
?? app/demo.py
?? app/demo_quicknotes/README.md
?? app/demo_quicknotes/backend/app/main.py
?? app/demo_quicknotes/backend/app/schemas.py
?? app/demo_quicknotes/backend/migrations/README.md
?? app/demo_quicknotes/backend/requirements.txt
?? app/demo_quicknotes/backend/seed.py
?? app/demo_quicknotes/backend/tests/test_api.py
?? app/demo_quicknotes/frontend/index.html
?? app/demo_quicknotes/frontend/package.json
?? app/demo_quicknotes/frontend/preview.html
?? app/demo_quicknotes/frontend/src/App.vue
?? app/demo_quicknotes/frontend/src/main.js
?? app/demo_quicknotes/frontend/vite.config.js
 M app/graph.py
 M app/integration_commands.py
 M app/llm_router.py
 M app/model.py
 M app/settings.py
?? tests/test_azure_provider.py
?? tests/test_demo.py
?? tests/test_gemini_only.py
?? tests/test_generation_reliability.py
 M tests/test_orchestration.py
```
