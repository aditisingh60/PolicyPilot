# Production Dockerfile for PolicyPilot FastAPI Backend (CPU-optimized for 512MB+ containers)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface \
    TOKENIZERS_PARALLELISM=false \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    MALLOC_ARENA_MAX=2 \
    EMBEDDING_BACKEND=onnx \
    ENVIRONMENT=production \
    DEBUG=false

WORKDIR /app

# Copy application source, evaluation assets, and bundled reference policy PDF
COPY app ./app
COPY evaluation ./evaluation
COPY data/NIST.AI.100-1.pdf ./data/NIST.AI.100-1.pdf
COPY pyproject.toml ./pyproject.toml

# Install the locked CPU runtime and cache MiniLM for offline inference.
COPY requirements-onnx.lock ./
RUN mkdir -p /app/data/chroma /app/data/uploads \
    && pip install -r requirements-onnx.lock \
    && python -c "from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2; ONNXMiniLM_L6_V2()._download_model_if_not_exists()"

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
    CMD python -c "from urllib.request import urlopen; import os; urlopen('http://127.0.0.1:' + os.getenv('PORT', '8000') + '/api/ready', timeout=9)"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
