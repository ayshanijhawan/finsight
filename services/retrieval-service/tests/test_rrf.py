import pytest

from retrieval.rrf import reciprocal_rank_fusion


def test_document_in_both_lists_outranks_single_list():
    fused = reciprocal_rank_fusion(
        [
            ["both", "vector-only"],
            ["both", "text-only"],
        ],
        k=60,
    )
    assert fused[0][0] == "both"
    assert fused[0][1] > fused[1][1]


def test_duplicate_id_in_one_list_is_counted_once():
    fused = reciprocal_rank_fusion([["a", "a", "b"]], k=60)
    scores = dict(fused)
    assert scores["a"] == pytest.approx(1 / 61)
    assert "b" in scores


def test_rrf_rejects_non_positive_k():
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([["a"]], k=0)
