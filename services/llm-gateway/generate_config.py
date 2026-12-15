"""Render a LiteLLM proxy config from the environment.

The proxy exposes two logical models:

* ``cheap`` — classification and planning
* ``strong`` — final synthesis

Both default to a local Ollama model so the stack runs with no paid API key.
Set ``CHEAP_MODEL_TARGET`` / ``STRONG_MODEL_TARGET`` to ``gpt-4o-mini`` or
``anthropic/claude-sonnet-4-5`` and export the matching provider key to switch.

Caching is Redis-backed. ``LITELLM_CACHE_MODE=exact`` (default) caches identical
requests. ``semantic`` adds embedding similarity, which needs an embedding
provider configured for LiteLLM (typically ``OPENAI_API_KEY``).
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _params(model: str, ollama_base: str) -> dict[str, Any]:
    params: dict[str, Any] = {"model": model}
    if model.startswith("ollama/"):
        params["api_base"] = ollama_base
    return params


def build_config(env: dict[str, str] | None = None) -> dict[str, Any]:
    env = env if env is not None else dict(os.environ)
    ollama_base = env.get("OLLAMA_API_BASE", "http://ollama:11434")
    cheap = env.get("CHEAP_MODEL_TARGET", "ollama/qwen2.5:0.5b")
    strong = env.get("STRONG_MODEL_TARGET", "ollama/qwen2.5:0.5b")
    redis_host = env.get("REDIS_HOST", "redis")
    redis_port = int(env.get("REDIS_PORT", "6379"))
    cache_mode = env.get("LITELLM_CACHE_MODE", "exact").strip().lower()
    master_key = env.get("LITELLM_MASTER_KEY", "sk-finsight-dev")
    rpm = int(env.get("LITELLM_RPM", "60"))
    tpm = int(env.get("LITELLM_TPM", "200000"))

    cache_params: dict[str, Any] = {
        "type": "redis",
        "host": redis_host,
        "port": redis_port,
        "supported_call_types": ["completion", "acompletion", "embedding", "aembedding"],
    }
    if cache_mode == "semantic":
        cache_params["mode"] = "semantic"
        cache_params["similarity_threshold"] = float(env.get("LITELLM_SEMANTIC_THRESHOLD", "0.85"))
        embedding_model = env.get("LITELLM_CACHE_EMBEDDING_MODEL", "text-embedding-3-small")
        cache_params["redis_semantic_cache_embedding_model"] = embedding_model

    callbacks: list[str] = []
    if env.get("LANGFUSE_PUBLIC_KEY") and env.get("LANGFUSE_SECRET_KEY"):
        callbacks.append("langfuse")

    general: dict[str, Any] = {"master_key": master_key}
    database_url = env.get("LITELLM_DATABASE_URL", "").strip()
    if database_url:
        # Spend logs and virtual-key budgets live in Postgres when this is set.
        general["database_url"] = database_url
    max_budget = env.get("LITELLM_MAX_BUDGET", "").strip()
    if max_budget:
        general["max_budget"] = float(max_budget)

    return {
        "model_list": [
            {
                "model_name": "cheap",
                "litellm_params": _params(cheap, ollama_base),
                "rpm": rpm,
                "tpm": tpm,
            },
            {
                "model_name": "strong",
                "litellm_params": _params(strong, ollama_base),
                "rpm": max(1, rpm // 2),
                "tpm": tpm,
            },
        ],
        "litellm_settings": {
            "cache": _bool(env.get("LITELLM_CACHE_ENABLED"), default=True),
            "cache_params": cache_params,
            "success_callback": callbacks,
            "num_retries": int(env.get("LITELLM_NUM_RETRIES", "2")),
            "request_timeout": int(env.get("LITELLM_REQUEST_TIMEOUT", "120")),
            "drop_params": True,
        },
        "router_settings": {
            "redis_host": redis_host,
            "redis_port": redis_port,
            "routing_strategy": "simple-shuffle",
        },
        "general_settings": general,
    }


def main(argv: list[str] | None = None) -> None:
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 1:
        print("usage: generate_config.py OUTPUT.json", file=sys.stderr)
        sys.exit(2)
    with open(argv[0], "w", encoding="utf-8") as handle:
        json.dump(build_config(), handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
