FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src

ENV PIP_DISABLE_PIP_VERSION_CHECK=1

RUN pip install --no-cache-dir .

EXPOSE 8003

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=8 \
    CMD curl -fsS http://localhost:8003/health || exit 1

CMD ["uvicorn", "agent.api:app", "--host", "0.0.0.0", "--port", "8003"]
