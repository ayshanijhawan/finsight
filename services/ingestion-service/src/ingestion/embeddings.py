"""Embedding providers.

`local` loads BAAI/bge-small-en-v1.5 via sentence-transformers (384 dims).
`openai` calls text-embedding-3-small (1536 dims) or another configured model.
`hash` is a deterministic bag-of-words vector used by unit tests and CI so
those jobs do not download model weights. Do not use `hash` in production.
"""

import hashlib
import math
import re
from abc import ABC, abstractmethod

import structlog

from .config import settings

logger = structlog.get_logger()

_TOKEN = re.compile(r"[a-z0-9]+")


class EmbeddingProvider(ABC):
    """Abstract embedding provider."""

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for a batch of texts."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Return the embedding dimension."""


class HashEmbeddingProvider(EmbeddingProvider):
    """Deterministic hashed embeddings for tests and offline CI."""

    def __init__(self, dimension: int | None = None):
        self._dimension = dimension or settings.embedding_dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self._dimension
        tokens = _TOKEN.findall(text.lower())
        if not tokens:
            return vector
        for token in tokens:
            digest = hashlib.sha256(token.encode()).digest()
            bucket = int.from_bytes(digest[:4], "little") % self._dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[bucket] += sign
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    @property
    def dimension(self) -> int:
        return self._dimension


class LocalEmbeddingProvider(EmbeddingProvider):
    """Local bge-small embeddings via sentence-transformers."""

    def __init__(self, model_name: str | None = None):
        self.model_name = model_name or settings.embedding_model
        self._model = None

    def _load(self):
        if self._model is None:
            logger.info("Loading local embedding model", model=self.model_name)
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return embeddings.tolist()

    @property
    def dimension(self) -> int:
        model = self._load()
        return int(model.get_sentence_embedding_dimension())


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """OpenAI embeddings (text-embedding-3-small by default)."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ):
        self._api_key = api_key if api_key is not None else settings.openai_api_key
        self.model = model or settings.openai_embedding_model
        self._base_url = base_url if base_url is not None else settings.openai_base_url
        self._client = None
        if "large" in self.model:
            self._dimension = 3072
        elif "small" in self.model or self.model.startswith("text-embedding-3"):
            self._dimension = 1536
        else:
            self._dimension = settings.embedding_dimension

    def _get_client(self):
        if self._client is None:
            from openai import AsyncOpenAI

            kwargs: dict = {"api_key": self._api_key or "missing"}
            if self._base_url:
                kwargs["base_url"] = self._base_url
            self._client = AsyncOpenAI(**kwargs)
        return self._client

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        client = self._get_client()
        all_embeddings: list[list[float]] = []
        batch_size = 64
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            response = await client.embeddings.create(input=batch, model=self.model)
            all_embeddings.extend(item.embedding for item in response.data)
        if all_embeddings:
            self._dimension = len(all_embeddings[0])
        return all_embeddings

    @property
    def dimension(self) -> int:
        return self._dimension


def get_embedding_provider() -> EmbeddingProvider:
    """Build the provider selected by ``EMBEDDING_PROVIDER``."""
    provider = settings.embedding_provider.lower().strip()
    if provider == "openai":
        if not settings.openai_api_key and not settings.openai_base_url:
            logger.warning("EMBEDDING_PROVIDER=openai but no API key; falling back to local bge-small")
            return LocalEmbeddingProvider()
        logger.info("Using OpenAI embeddings", model=settings.openai_embedding_model)
        return OpenAIEmbeddingProvider()
    if provider == "hash":
        logger.info("Using hash embeddings (tests/CI only)", dimension=settings.embedding_dimension)
        return HashEmbeddingProvider()
    logger.info("Using local embeddings", model=settings.embedding_model)
    return LocalEmbeddingProvider()
