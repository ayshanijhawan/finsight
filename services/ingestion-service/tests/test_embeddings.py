import pytest

from ingestion.embeddings import HashEmbeddingProvider


@pytest.mark.asyncio
async def test_hash_embeddings_are_deterministic_and_normalized():
    provider = HashEmbeddingProvider(dimension=32)
    first = await provider.embed(["revenue growth and credit losses"])
    second = await provider.embed(["revenue growth and credit losses"])
    assert first == second
    assert len(first[0]) == 32
    norm = sum(v * v for v in first[0]) ** 0.5
    assert norm == pytest.approx(1.0, abs=1e-6)


@pytest.mark.asyncio
async def test_hash_embeddings_differ_for_different_text():
    provider = HashEmbeddingProvider(dimension=32)
    vectors = await provider.embed(["apple iphone risk", "bank credit provision"])
    assert vectors[0] != vectors[1]
