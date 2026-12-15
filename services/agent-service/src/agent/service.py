"""Orchestrate the graph, the strong model, and the grounding check."""

from collections.abc import AsyncIterator
from typing import Any

import structlog

from .config import settings
from .graph import build_graph
from .guardrails import apply_grounding, citations_from
from .llm import LiteLLMClient
from .synthesize import deterministic_answer, synthesis_messages
from .tools import ToolRunner

logger = structlog.get_logger()


class ResearchAgent:
    def __init__(
        self,
        tools: ToolRunner | None = None,
        llm: LiteLLMClient | None = None,
        answer_mode: str | None = None,
        planner_mode: str | None = None,
    ):
        self.tools = tools or ToolRunner()
        self.llm = llm if llm is not None else LiteLLMClient()
        self.answer_mode = answer_mode or settings.answer_mode
        self.graph = build_graph(self.tools, llm=self.llm, planner_mode=planner_mode)

    async def gather(self, question: str, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        state = await self.graph.ainvoke({"question": question, "filters": filters or {}})
        chunks = state.get("chunks") or []
        metrics = state.get("metrics") or []
        return {
            "plan": state.get("plan"),
            "chunks": chunks,
            "metrics": metrics,
            "dropped_chunks": state.get("dropped_chunks") or [],
            "citations": citations_from(chunks, metrics),
        }

    async def answer(self, question: str, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        gathered = await self.gather(question, filters)
        draft = await self._draft(question, gathered["chunks"], gathered["metrics"])
        text, grounded = apply_grounding(draft, gathered["chunks"], gathered["metrics"])
        return {**gathered, "answer": text, "grounded": grounded}

    async def stream(self, question: str, filters: dict[str, Any] | None = None) -> AsyncIterator[dict[str, Any]]:
        gathered = await self.gather(question, filters)
        for citation in gathered["citations"]:
            yield {"event": "citation", "data": citation}
        yield {
            "event": "plan",
            "data": {
                "source": (gathered["plan"] or {}).get("source"),
                "steps": [step.get("tool") for step in (gathered["plan"] or {}).get("steps", [])],
            },
        }

        if not gathered["chunks"] and not gathered["metrics"]:
            text, grounded = apply_grounding("", [], [])
            yield {"event": "token", "data": {"text": text}}
            yield {"event": "done", "data": {"answer": text, "grounded": grounded, "citations": []}}
            return

        if self.answer_mode != "llm":
            draft = deterministic_answer(question, gathered["chunks"], gathered["metrics"])
            text, grounded = apply_grounding(draft, gathered["chunks"], gathered["metrics"])
            for piece in _pieces(text):
                yield {"event": "token", "data": {"text": piece}}
            yield {"event": "done", "data": {"answer": text, "grounded": grounded, "citations": gathered["citations"]}}
            return

        messages = synthesis_messages(question, gathered["chunks"], gathered["metrics"])
        parts: list[str] = []
        try:
            async for token in self.llm.stream(settings.strong_model, messages):
                parts.append(token)
                yield {"event": "token", "data": {"text": token}}
        except Exception as exc:
            logger.warning("Strong model stream failed; using deterministic answer", error=str(exc))
            parts = [deterministic_answer(question, gathered["chunks"], gathered["metrics"])]
            yield {"event": "token", "data": {"text": parts[0]}}

        draft = "".join(parts)
        text, grounded = apply_grounding(draft, gathered["chunks"], gathered["metrics"])
        if text != draft:
            # The streamed draft failed the grounding check. Tell the client to replace it.
            yield {"event": "replace", "data": {"text": text}}
        yield {
            "event": "done",
            "data": {"answer": text, "grounded": grounded, "citations": gathered["citations"]},
        }

    async def _draft(self, question: str, chunks: list, metrics: list) -> str:
        if self.answer_mode != "llm":
            return deterministic_answer(question, chunks, metrics)
        try:
            return await self.llm.complete(
                settings.strong_model,
                synthesis_messages(question, chunks, metrics),
            )
        except Exception as exc:
            logger.warning("Strong model failed; using deterministic answer", error=str(exc))
            return deterministic_answer(question, chunks, metrics)


def _pieces(text: str, size: int = 48) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)] or [text]
