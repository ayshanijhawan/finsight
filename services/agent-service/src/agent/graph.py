"""LangGraph: plan, call tools, filter injections.

Synthesis is streamed by the API after this graph returns evidence, so token
events can be flushed to the UI without buffering the whole completion inside
a graph node.
"""

from typing import Any, TypedDict

import structlog
from langgraph.graph import END, StateGraph

from .config import settings
from .guardrails import filter_chunks
from .planner import PLANNER_SYSTEM, heuristic_plan, parse_llm_plan
from .tools import ToolRunner

logger = structlog.get_logger()


class AgentState(TypedDict, total=False):
    question: str
    filters: dict[str, Any]
    plan: dict[str, Any]
    chunks: list[dict[str, Any]]
    metrics: list[dict[str, Any]]
    dropped_chunks: list[str]


def build_graph(tools: ToolRunner, llm=None, planner_mode: str | None = None):
    mode = planner_mode if planner_mode is not None else settings.planner_mode

    async def plan_node(state: AgentState) -> dict[str, Any]:
        question = state["question"]
        filters = state.get("filters") or {}
        fallback = heuristic_plan(question, filters)
        if mode == "llm" and llm is not None:
            try:
                raw = await llm.complete(
                    settings.cheap_model,
                    [
                        {"role": "system", "content": PLANNER_SYSTEM},
                        {"role": "user", "content": question},
                    ],
                )
                parsed = parse_llm_plan(raw, question, filters)
                if parsed:
                    logger.info("Planner used cheap model", steps=len(parsed["steps"]))
                    return {"plan": parsed}
                logger.info("Cheap model plan rejected; using heuristic")
            except Exception as exc:
                logger.warning("Cheap model planner failed; using heuristic", error=str(exc))
        return {"plan": fallback}

    async def tool_node(state: AgentState) -> dict[str, Any]:
        chunks: list[dict[str, Any]] = []
        metrics: list[dict[str, Any]] = []
        seen_chunks: set[str] = set()
        seen_metrics: set[tuple] = set()
        for step in state.get("plan", {}).get("steps", []):
            result = await tools.execute(step)
            for chunk in result["chunks"]:
                key = str(chunk.get("id") or chunk.get("content"))
                if key not in seen_chunks:
                    seen_chunks.add(key)
                    chunks.append(chunk)
            for metric in result["metrics"]:
                key = (
                    metric.get("ticker"),
                    metric.get("concept"),
                    metric.get("fiscal_year"),
                    metric.get("fiscal_period"),
                )
                if key not in seen_metrics:
                    seen_metrics.add(key)
                    metrics.append(metric)
        kept, dropped = filter_chunks(chunks)
        if dropped:
            logger.info("Dropped injected chunks", ids=dropped)
        return {"chunks": kept, "metrics": metrics, "dropped_chunks": dropped}

    graph = StateGraph(AgentState)
    graph.add_node("plan", plan_node)
    graph.add_node("tools", tool_node)
    graph.set_entry_point("plan")
    graph.add_edge("plan", "tools")
    graph.add_edge("tools", END)
    return graph.compile()
