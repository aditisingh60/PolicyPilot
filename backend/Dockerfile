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

# Install minimal system dependencies for PyTorch/ChromaDB and container healthchecks
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch first so pip skips ~3.5GB of NVIDIA CUDA packages
COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install --index-url https://download.pytorch.org/whl/cpu torch \
    && pip install -r requirements.txt

# Pre-cache lightweight ONNX MiniLM-L6-v2 model in image for sub-512MB runtime memory & fast cold starts
RUN python -c "from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2; ONNXMiniLM_L6_V2()._download_model_if_not_exists()"

# Copy application source, evaluation assets, and bundled reference policy PDF
COPY app ./app
COPY evaluation ./evaluation
COPY data/NIST.AI.100-1.pdf ./data/NIST.AI.100-1.pdf
COPY pyproject.toml ./pyproject.toml

RUN mkdir -p /app/data/chroma /app/data/uploads

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
    CMD sh -c 'curl -fsS "http://127.0.0.1:${PORT:-8000}/api/health" || exit 1'

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
