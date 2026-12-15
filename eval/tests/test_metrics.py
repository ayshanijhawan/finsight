from evalkit.metrics import answer_relevancy, context_precision, context_recall, faithfulness


def test_faithfulness_accepts_supported_sentences():
    score = faithfulness(
        "Supply chain concentration remains a risk factor.",
        ["Risk factors include supply chain concentration and App Store regulation."],
    )
    assert score == 1.0


def test_faithfulness_rejects_unsupported_numbers():
    score = faithfulness(
        "Revenue was exactly 999999999999 according to the filing.",
        ["Services revenue grew during the year."],
    )
    assert score == 0.0


def test_relevancy_and_context_metrics():
    assert answer_relevancy("Apple risk factors", "Apple risk factors discuss supply chain.") > 0.5
    assert context_precision(["a", "b"], ["a"]) == 0.5
    assert context_recall(["a"], ["a", "b"]) == 0.5
    assert context_recall([], []) == 1.0
