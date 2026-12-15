"""OpenAI-compatible client for the LiteLLM proxy."""

from collections.abc import AsyncIterator

import httpx
import structlog

from .config import settings

logger = structlog.get_logger()


class LiteLLMClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None, timeout: float | None = None):
        self.base_url = (base_url or settings.litellm_base_url).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.litellm_api_key
        self.timeout = timeout or settings.request_timeout_seconds

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    async def complete(self, model: str, messages: list[dict[str, str]], temperature: float = 0.0) -> str:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json={"model": model, "messages": messages, "temperature": temperature},
            )
            response.raise_for_status()
            payload = response.json()
            cost = response.headers.get("x-litellm-response-cost")
            if cost:
                logger.info("LLM cost", model=model, cost=cost)
            return payload["choices"][0]["message"]["content"]

    async def stream(self, model: str, messages: list[dict[str, str]], temperature: float = 0.1) -> AsyncIterator[str]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json={"model": model, "messages": messages, "temperature": temperature, "stream": True},
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[len("data:") :].strip()
                    if data == "[DONE]":
                        break
                    import json

                    try:
                        payload = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    delta = payload.get("choices", [{}])[0].get("delta", {}).get("content")
                    if delta:
                        yield delta
