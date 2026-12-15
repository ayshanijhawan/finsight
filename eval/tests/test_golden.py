import json
from pathlib import Path

import pytest

from evalkit.harness import evaluate, load_questions

THRESHOLDS = json.loads((Path(__file__).resolve().parents[1] / "thresholds.json").read_text())


def test_golden_set_has_about_twenty_questions():
    questions = load_questions()
    assert len(questions) >= 20
    assert any(question.get("expect_refusal") for question in questions)


@pytest.mark.asyncio
async def test_golden_set_meets_ragas_thresholds():
    rows, summary = await evaluate()
    failures = {name: (summary[name], floor) for name, floor in THRESHOLDS.items() if summary[name] + 1e-9 < floor}
    detail = "\n".join(
        f"{row['id']}: faith={row['faithfulness']:.2f} rel={row['answer_relevancy']:.2f} "
        f"prec={row['context_precision']:.2f} rec={row['context_recall']:.2f} sources={row['retrieved']}"
        for row in rows
    )
    assert not failures, f"thresholds missed: {failures}\nmeans={summary}\n{detail}"
