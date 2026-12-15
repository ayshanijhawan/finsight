FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src

# INSTALL_EMBEDDINGS=true adds sentence-transformers (bge-small). The default
# image stays small and uses EMBEDDING_PROVIDER=hash. Flip the build arg when
# you want local bge embeddings.
ARG INSTALL_EMBEDDINGS=false
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/models \
    TRANSFORMERS_CACHE=/models \
    SENTENCE_TRANSFORMERS_HOME=/models \
    TOKENIZERS_PARALLELISM=false
RUN if [ "$INSTALL_EMBEDDINGS" = "true" ]; then pip install --no-cache-dir ".[embeddings]"; else pip install --no-cache-dir .; fi

EXPOSE 8001

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=8 \
    CMD curl -fsS http://localhost:8001/health || exit 1

CMD ["uvicorn", "ingestion.api:app", "--host", "0.0.0.0", "--port", "8001"]
