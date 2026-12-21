# Production Dockerfile for Site Studio Orchestrator (Python / FastAPI / LangGraph)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production \
    APP_HOST=0.0.0.0 \
    APP_PORT=8001 \
    SITE_STUDIO_STATE_DIR=/data/state \
    CHECKPOINTS_DIR=/data/checkpoints

WORKDIR /app

# Create non-root user and persistent state + checkpoint directories
RUN groupadd --system studio && useradd --system --gid studio studio \
    && mkdir -p /data/state /data/checkpoints \
    && chown -R studio:studio /data /app

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY app ./app
COPY docs ./docs
COPY benchmark ./benchmark
COPY run_local.py ./

USER studio

EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/healthz', timeout=4).read()"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
