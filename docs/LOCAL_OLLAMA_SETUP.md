# Local Ollama Setup (`qwen2.5-coder:7b`)

This guide explains how to connect all six Site Studio agents to your local **Ollama `qwen2.5-coder:7b`** model after downloading the project ZIP.

## 1. Prerequisites
- Node.js 22+ and npm
- Ollama installed locally (Windows, macOS, or Linux)
- At least 8 GB VRAM (or 16 GB system RAM for CPU fallback)

## 2. Pull and Verify `qwen2.5-coder:7b`
Run these commands in your terminal:

```bash
ollama pull qwen2.5-coder:7b
ollama list
```

Start the Ollama server (if it is not already running as a background service):

```bash
ollama serve
```

Verify the API responds on port 11434:

```bash
curl http://127.0.0.1:11434/api/tags
```

## 3. Configure `.env`
Copy `.env.example` to `.env` and enable your local Ollama endpoint:

```env
APP_ENV=development
APP_HOST=0.0.0.0
APP_PORT=3000
API_KEY=

OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5-coder:7b
OLLAMA_API_KEY=
OLLAMA_THINK=false
OLLAMA_NUM_CTX=16384
MODEL_TIMEOUT_SECONDS=180
MAX_REPAIRS=1
MAX_RUNS_PER_PROCESS=4
MAX_RUN_DURATION_SECONDS=900
```

When `OLLAMA_BASE_URL` is blank, Site Studio runs in **Preview Adapter** mode so the UI and live preview remain testable without a local GPU. As soon as `OLLAMA_BASE_URL` is set, all six agents automatically switch to real HTTP calls against `/api/chat`.

## 4. Tuning `qwen2.5-coder:7b` for Reliable Output
- **Context window (`OLLAMA_NUM_CTX`)**: Keep at `16384` (or `8192` on 8 GB GPUs) so full code bundles fit without truncation.
- **Extended thinking (`OLLAMA_THINK`)**: Keep `false` for faster, cleaner JSON output matching Pydantic/TypeScript schemas.
- **No `num_predict` cap**: The adapter intentionally omits `num_predict` so large Vue/FastAPI files are never cut off mid-file.
- **Automatic fence stripping**: If a 7B model wraps JSON inside triple backticks, the adapter strips them cleanly before parsing.
- **Retries**: Transient HTTP 502/503/504 responses are retried up to 3 times with backoff.

## 5. Run Site Studio Locally
```bash
npm install
npm run dev
```

Open `http://localhost:3000` in your browser. The status label beside the prompt box will read **Ollama live** when connected.

## 6. One-Command Docker Option
If you prefer Docker Compose with bundled Ollama:

```bash
docker compose up --build
docker compose exec ollama ollama pull qwen2.5-coder:7b
```
