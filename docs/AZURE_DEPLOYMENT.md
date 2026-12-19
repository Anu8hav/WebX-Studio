# Azure Cloud Deployment Guide

This blueprint deploys Site Studio Orchestrator to **Microsoft Azure** with production security boundaries, private secrets management, and optional GPU hosting for `qwen2.5-coder:7b`.

## Recommended Azure Architecture
- **Orchestrator Web + API**: Azure Container Apps (ingress on port `3000`, autoscaling, health probe at `GET /healthz`).
- **Container Registry**: Azure Container Registry (ACR).
- **Secrets**: Azure Key Vault mapped to Container App secrets (`API_KEY`, `OLLAMA_API_KEY`, `DATABASE_URL`).
- **Persistent State & Generated Apps DB**: Azure Database for PostgreSQL Flexible Server (replace in-memory `RunStore` in `src/store.ts` with `pg` or Drizzle for multi-replica persistence).
- **LLM Backend (`qwen2.5-coder:7b`)**:
  - Option A (Self-hosted Ollama): Azure Container Apps GPU (`Consumption-GPU-NC8as-T4`) or a dedicated VM (`Standard_NC4as_T4_v3`) running Ollama on a private VNet subnet.
  - Option B (Hybrid Local Dev): Keep Ollama on your local machine during development and point Azure Container Apps at a secured private endpoint when ready.
- **Isolated Preview / Build Runner (Tier 2)**: Azure Container Apps Jobs triggered asynchronously on approved candidates.
- **Observability**: Application Insights + OpenTelemetry exporter.

## Step 1: Set Variables & Create Resource Group
```bash
RESOURCE_GROUP="rg-site-studio"
LOCATION="eastus"
ACR_NAME="acrsitestudio$RANDOM"
APP_NAME="site-studio-orchestrator"
ENV_NAME="cae-site-studio"

az group create --name $RESOURCE_GROUP --location $LOCATION
az acr create --resource-group $RESOURCE_GROUP --name $ACR_NAME --sku Basic --admin-enabled true
```

## Step 2: Build & Push Docker Image
```bash
az acr build --registry $ACR_NAME --image site-studio:v1 .
```

## Step 3: Create Container Apps Environment & Deploy
Generate a strong `API_KEY` before deploying (production mode refuses to boot without `API_KEY`):

```bash
az containerapp env create \
  --name $ENV_NAME \
  --resource-group $RESOURCE_GROUP \
  --location $LOCATION

az containerapp create \
  --name $APP_NAME \
  --resource-group $RESOURCE_GROUP \
  --environment $ENV_NAME \
  --image "$ACR_NAME.azurecr.io/site-studio:v1" \
  --target-port 3000 \
  --ingress external \
  --registry-server "$ACR_NAME.azurecr.io" \
  --secrets "api-key=<YOUR_STRONG_API_KEY>" \
  --env-vars \
    "APP_ENV=production" \
    "APP_HOST=0.0.0.0" \
    "APP_PORT=3000" \
    "API_KEY=secretref:api-key" \
    "OLLAMA_BASE_URL=<PRIVATE_OLLAMA_URL>" \
    "OLLAMA_MODEL=qwen2.5-coder:7b" \
    "OLLAMA_NUM_CTX=16384" \
    "MAX_REPAIRS=1"
```

## Step 4: Configure Health Probe & TLS
- Point Container Apps **Readiness** and **Liveness** probes to `GET /healthz` on port `3000`.
- Azure Container Apps automatically provisions managed HTTPS/TLS certificates on your default `*.azurecontainerapps.io` domain or custom domain.

## Step 5: Production Checklist (Before Opening to Users)
1. Replace in-memory `RunStore` (`src/store.ts`) with PostgreSQL Flexible Server so runs survive restarts and horizontal scaling.
2. Add user authentication (Microsoft Entra ID / Azure AD Easy Auth on Container Apps).
3. Restrict `OLLAMA_BASE_URL` to a private VNet subnet (never expose port 11434 publicly).
4. Route generated candidate builds to an isolated Azure Container Apps Job with no outbound network access.
5. Store all secrets in Azure Key Vault using Managed Identity.
