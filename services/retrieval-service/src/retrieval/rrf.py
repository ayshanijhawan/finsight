"""Reciprocal rank fusion.

Combines ranked lists from independent retrievers without needing their scores
to live on the same scale. With k=60 a document that is rank 1 in both lists
outranks one that is rank 1 in only one list.
"""

from collections import defaultdict


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Fuse ranked id lists. Earlier positions score higher. Ties break by id."""
    if k < 1:
        raise ValueError("RRF k must be >= 1")
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        seen: set[str] = set()
        for rank, doc_id in enumerate(ranking, start=1):
            if doc_id in seen:
                continue
            seen.add(doc_id)
            scores[doc_id] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
