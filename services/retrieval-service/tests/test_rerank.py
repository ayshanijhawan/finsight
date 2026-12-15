from retrieval.rerank import Reranker


def test_overlap_reranker_prefers_the_matching_passage():
    reranker = Reranker(provider="overlap")
    scores = reranker.score(
        "provision for credit losses",
        [
            "The company designs consumer electronics and services.",
            "Provision for credit losses increased on commercial real estate.",
        ],
    )
    assert scores[1] > scores[0]
