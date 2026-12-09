# MAITRI backend image: FastAPI + pretrained-model inference (CPU only). Build context = repository root.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1

# libgl/glib: OpenCV runtime; libsndfile: soundfile; ffmpeg not needed (audio arrives as raw PCM)
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libsndfile1 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
# CPU-only torch wheel keeps the image ~2 GB smaller than the default CUDA build; pytest is a dev dependency
RUN pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.9" \
    && grep -viE '^(torch|pytest)' requirements.txt > /tmp/req.txt && pip install -r /tmp/req.txt

COPY backend ./backend
COPY migrations ./migrations
COPY alembic.ini .
COPY scripts ./scripts

# Non-root runtime user; /data (readings DB fallback, reports) and /models are volumes
RUN useradd --system --uid 10001 --home /app maitri && mkdir -p /data /models /app/data /app/reports \
    && chown -R maitri /data /models /app/data /app/reports
USER maitri

ENV MAITRI_ENV=production MAITRI_MODELS_DIR=/models MAITRI_SERVE_FRONTEND=0 MAITRI_TRUST_PROXY=true
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD curl -fs http://127.0.0.1:8000/healthz || exit 1

# Migrations run automatically in the app lifespan (alembic upgrade head) before it accepts traffic.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
