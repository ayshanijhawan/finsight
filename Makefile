.PHONY: test test-python test-java test-ui test-eval up down

test: test-python test-java test-ui test-eval

test-python:
	cd services/ingestion-service && python -m pip install -q -e ".[dev]" && ruff check src tests && pytest -q
	cd services/retrieval-service && python -m pip install -q -e ".[dev]" && ruff check src tests && pytest -q
	cd services/agent-service && python -m pip install -q -e ".[dev]" && ruff check src tests && pytest -q
	cd services/llm-gateway && python -m pip install -q ruff pytest && ruff check generate_config.py tests && pytest -q

test-java:
	cd services/api-gateway && mvn -q test

test-ui:
	cd services/ui && npm ci && npm run lint && node --experimental-strip-types --test lib/sse.test.mjs

test-eval:
	python -m pip install -q -e services/agent-service pytest pytest-asyncio ruff
	cd eval && ruff check src tests && pytest -q

up:
	docker compose up --build

down:
	docker compose down
