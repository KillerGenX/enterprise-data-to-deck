# =============================================================================
# DeckArchitect v3.0 — Production FastAPI Container
# Compatible with Hugging Face Spaces (Docker SDK, port 7860, non-root UID 1000),
# Google Cloud Run, Render, and local Docker / VPS deployments.
# =============================================================================

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860 \
    APP_DEFAULT_MODE=demo

# Create non-root user (required by Hugging Face Spaces security policy)
RUN useradd -m -u 1000 appuser

WORKDIR /app

# Install Python dependencies first for layer caching
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/backend/requirements.txt

# Copy backend source and create writable runtime directories
COPY backend /app/backend
RUN mkdir -p \
    /app/backend/duckdb_stores \
    /app/backend/pptx_templates \
    /app/backend/user_assets \
    /app/backend/asset_cache \
    && chown -R appuser:appuser /app

USER appuser

WORKDIR /app/backend
EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"7860\")}/api/v1/health')"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
