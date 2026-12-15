FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src

ARG INSTALL_EMBEDDINGS=false
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/models \
    TRANSFORMERS_CACHE=/models \
    SENTENCE_TRANSFORMERS_HOME=/models \
    TOKENIZERS_PARALLELISM=false
RUN if [ "$INSTALL_EMBEDDINGS" = "true" ]; then pip install --no-cache-dir ".[embeddings]"; else pip install --no-cache-dir .; fi

EXPOSE 8002

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=8 \
    CMD curl -fsS http://localhost:8002/health || exit 1

CMD ["uvicorn", "retrieval.api:app", "--host", "0.0.0.0", "--port", "8002"]
