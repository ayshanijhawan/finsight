"""Cross-encoder reranking.

The production path loads ``BAAI/bge-reranker-base`` through sentence-transformers.
``overlap`` is a lexical scorer used by unit tests and CI so those jobs do not
download the checkpoint.
"""

import re

import structlog

from .config import settings

logger = structlog.get_logger()
_TOKEN = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text.lower()))


def overlap_scores(query: str, documents: list[str]) -> list[float]:
    query_tokens = _tokens(query)
    if not query_tokens:
        return [0.0 for _ in documents]
    scores = []
    for document in documents:
        doc_tokens = _tokens(document)
        if not doc_tokens:
            scores.append(0.0)
            continue
        overlap = len(query_tokens & doc_tokens)
        scores.append(overlap / len(query_tokens))
    return scores


class Reranker:
    def __init__(self, provider: str | None = None):
        self.provider = (provider or settings.reranker_provider).lower().strip()
        self._model = None

    def score(self, query: str, documents: list[str]) -> list[float]:
        if not documents:
            return []
        if self.provider == "overlap":
            return overlap_scores(query, documents)
        return self._cross_encode(query, documents)

    def _cross_encode(self, query: str, documents: list[str]) -> list[float]:
        if self._model is None:
            logger.info("Loading cross-encoder", model=settings.reranker_model)
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(settings.reranker_model)
        pairs = [(query, document) for document in documents]
        raw = self._model.predict(pairs, show_progress_bar=False)
        return [float(score) for score in raw]
