"""Query embedders. Must use the same model and dimension as ingestion."""

import hashlib
import math
import re

import structlog

from .config import settings

logger = structlog.get_logger()
_TOKEN = re.compile(r"[a-z0-9]+")


class QueryEmbedder:
    def __init__(self):
        self.provider = settings.embedding_provider.lower().strip()
        self._model = None
        self._client = None

    async def embed(self, text: str) -> list[float]:
        if self.provider == "hash":
            return _hash_embed(text, settings.embedding_dimension)
        if self.provider == "openai" and (settings.openai_api_key or settings.openai_base_url):
            return await self._embed_openai(text)
        return self._embed_local(text)

    def _embed_local(self, text: str) -> list[float]:
        if self._model is None:
            logger.info("Loading query embedding model", model=settings.embedding_model)
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(settings.embedding_model)
        vector = self._model.encode([text], normalize_embeddings=True, show_progress_bar=False)[0]
        return vector.tolist()

    async def _embed_openai(self, text: str) -> list[float]:
        if self._client is None:
            from openai import AsyncOpenAI

            kwargs = {"api_key": settings.openai_api_key or "missing"}
            if settings.openai_base_url:
                kwargs["base_url"] = settings.openai_base_url
            self._client = AsyncOpenAI(**kwargs)
        response = await self._client.embeddings.create(input=[text], model=settings.openai_embedding_model)
        return response.data[0].embedding


def _hash_embed(text: str, dimension: int) -> list[float]:
    vector = [0.0] * dimension
    tokens = _TOKEN.findall(text.lower())
    if not tokens:
        return vector
    for token in tokens:
        digest = hashlib.sha256(token.encode()).digest()
        bucket = int.from_bytes(digest[:4], "little") % dimension
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[bucket] += sign
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]
