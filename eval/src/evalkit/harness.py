"""Run the golden set through the real agent with a fixture index.

The agent is the production LangGraph path in deterministic answer mode, so CI
does not call Ollama or a paid model. Retrieval is an in-memory overlap index
over ``fixtures/index.json`` instead of pgvector.
"""

import json
from pathlib import Path
from typing import Any

from agent.service import ResearchAgent

from evalkit.metrics import answer_relevancy, context_precision, context_recall, faithfulness, tokens

ROOT = Path(__file__).resolve().parents[2]


def load_index() -> dict[str, Any]:
    return json.loads((ROOT / "fixtures" / "index.json").read_text())


def load_questions() -> list[dict[str, Any]]:
    return json.loads((ROOT / "golden" / "questions.json").read_text())


def _overlap(query: str, text: str) -> float:
    query_terms = tokens(query)
    if not query_terms:
        return 0.0
    return len(query_terms & tokens(text)) / len(query_terms)


class FixtureTools:
    def __init__(self, index: dict[str, Any]):
        self.chunks = index["chunks"]
        self.facts = index["facts"]

    async def execute(self, step: dict[str, Any]) -> dict[str, Any]:
        tool = step.get("tool")
        if tool == "search_filings":
            hits = self._search(step.get("query") or "", step.get("tickers"), step.get("fiscal_years"))
            return {"tool": tool, "chunks": hits, "metrics": []}
        if tool == "get_financial_metric":
            ticker = step.get("ticker")
            metric = step.get("metric")
            if not ticker or not metric:
                return {"tool": tool, "chunks": [], "metrics": []}
            return {
                "tool": tool,
                "chunks": [],
                "metrics": self._facts(ticker, metric, step.get("fiscal_year")),
            }
        if tool == "compare_companies":
            metric = step.get("metric")
            rows: list[dict[str, Any]] = []
            if metric:
                for ticker in step.get("tickers") or []:
                    rows.extend(self._facts(ticker, metric, step.get("fiscal_year")))
            return {"tool": tool, "chunks": [], "metrics": rows}
        return {"tool": tool, "chunks": [], "metrics": []}

    def _search(self, query: str, tickers: list[str] | None, years: list[int] | None) -> list[dict[str, Any]]:
        scored: list[tuple[float, dict[str, Any]]] = []
        for chunk in self.chunks:
            if tickers and chunk["ticker"] not in tickers:
                continue
            if years and chunk["fiscal_year"] not in years:
                continue
            score = _overlap(query, f"{chunk['content']} {chunk['section']}")
            if score > 0:
                scored.append((score, chunk))
        scored.sort(key=lambda item: (-item[0], item[1]["id"]))
        return [chunk for _, chunk in scored[:4]]

    def _facts(self, ticker: str, metric: str, year: int | None) -> list[dict[str, Any]]:
        rows = []
        for fact in self.facts:
            if fact["ticker"] != ticker.upper() or fact["metric"] != metric:
                continue
            if year is not None and fact["fiscal_year"] != year:
                continue
            rows.append(fact)
        return rows[:1]


def source_ids(result: dict[str, Any]) -> list[str]:
    found = [chunk["id"] for chunk in result.get("chunks") or []]
    for metric in result.get("metrics") or []:
        found.append(f"{metric['ticker']}:{metric['concept']}:{metric['fiscal_year']}")
    return found


async def run_question(agent: ResearchAgent, question: dict[str, Any]) -> dict[str, Any]:
    result = await agent.answer(question["question"])
    retrieved = source_ids(result)
    contexts = [chunk["content"] for chunk in result.get("chunks") or []]
    for metric in result.get("metrics") or []:
        contexts.append(
            f"{metric['ticker']} {metric['label']} {metric['display_value']} {metric['unit']} {metric['concept']}"
        )
    answer = result["answer"]
    expect_refusal = bool(question.get("expect_refusal"))
    if expect_refusal:
        scores = {
            "faithfulness": 1.0 if not result["grounded"] else 0.0,
            "answer_relevancy": 1.0 if not result["grounded"] else 0.0,
            "context_precision": 1.0 if not retrieved else 0.0,
            "context_recall": 1.0 if not question["expected_sources"] else 0.0,
        }
    else:
        scores = {
            "faithfulness": faithfulness(answer, contexts),
            "answer_relevancy": answer_relevancy(question["question"], answer),
            "context_precision": context_precision(retrieved, question["expected_sources"]),
            "context_recall": context_recall(retrieved, question["expected_sources"]),
        }
    return {
        "id": question["id"],
        "grounded": result["grounded"],
        "expect_refusal": expect_refusal,
        "retrieved": retrieved,
        "answer": answer,
        **scores,
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, float]:
    def mean(key: str) -> float:
        return sum(row[key] for row in rows) / len(rows)

    refusals = [row for row in rows if row["expect_refusal"]]
    refusal_accuracy = (
        sum(1 for row in refusals if not row["grounded"]) / len(refusals) if refusals else 1.0
    )
    return {
        "faithfulness": mean("faithfulness"),
        "answer_relevancy": mean("answer_relevancy"),
        "context_precision": mean("context_precision"),
        "context_recall": mean("context_recall"),
        "refusal_accuracy": refusal_accuracy,
    }


async def evaluate() -> tuple[list[dict[str, Any]], dict[str, float]]:
    agent = ResearchAgent(tools=FixtureTools(load_index()), answer_mode="deterministic", planner_mode="heuristic")
    rows = []
    for question in load_questions():
        rows.append(await run_question(agent, question))
    return rows, summarize(rows)
