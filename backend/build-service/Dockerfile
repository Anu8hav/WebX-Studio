FROM python:3.11-slim

WORKDIR /app

# Reproducible dependencies first (better layer caching).
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Build Service listens on port 8002.
EXPOSE 8002
ENV APP_PORT=8002

# Health: GET http://0.0.0.0:8002/health
# Readiness: GET http://0.0.0.0:8002/ready
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]
