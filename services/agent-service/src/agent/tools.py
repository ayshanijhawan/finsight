"""Tools used by the LangGraph agent and the MCP server.

``search_filings`` calls retrieval-service. Numeric tools read XBRL rows from
Postgres and never ask the model to parse a number out of prose.
"""

from typing import Any

import httpx
import structlog

from .config import settings
from .facts import FactStore

logger = structlog.get_logger()


class RetrievalClient:
    def __init__(self, base_url: str | None = None, timeout: float | None = None):
        self.base_url = (base_url or settings.retrieval_url).rstrip("/")
        self.timeout = timeout or settings.request_timeout_seconds

    async def search(
        self,
        query: str,
        tickers: list[str] | None = None,
        fiscal_years: list[int] | None = None,
        form_types: list[str] | None = None,
        sections: list[str] | None = None,
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        payload = {
            "query": query,
            "tickers": tickers,
            "fiscal_years": fiscal_years,
            "form_types": form_types,
            "sections": sections,
            "top_k": top_k,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(f"{self.base_url}/search", json=payload)
            response.raise_for_status()
            return response.json().get("hits", [])


class ToolRunner:
    def __init__(self, retrieval: RetrievalClient | None = None, facts: FactStore | None = None):
        self.retrieval = retrieval or RetrievalClient()
        self.facts = facts or FactStore()

    async def execute(self, step: dict[str, Any]) -> dict[str, Any]:
        tool = step.get("tool")
        if tool == "search_filings":
            hits = await self.retrieval.search(
                query=step.get("query") or "",
                tickers=step.get("tickers"),
                fiscal_years=step.get("fiscal_years"),
                sections=step.get("sections"),
                top_k=int(step.get("top_k") or 5),
            )
            return {"tool": tool, "chunks": hits, "metrics": []}
        if tool == "get_financial_metric":
            ticker = step.get("ticker")
            metric_key = step.get("metric")
            if not ticker or not metric_key:
                logger.warning("Incomplete metric step", step=step)
                return {"tool": tool, "chunks": [], "metrics": []}
            rows = self.facts.lookup(
                ticker=ticker,
                metric_key=metric_key,
                fiscal_year=step.get("fiscal_year"),
                fiscal_period=step.get("fiscal_period"),
            )
            return {"tool": tool, "chunks": [], "metrics": rows}
        if tool == "compare_companies":
            metric_key = step.get("metric")
            if not metric_key:
                logger.warning("Incomplete compare step", step=step)
                return {"tool": tool, "chunks": [], "metrics": []}
            metrics: list[dict[str, Any]] = []
            for ticker in step.get("tickers") or []:
                metrics.extend(
                    self.facts.lookup(
                        ticker=ticker,
                        metric_key=metric_key,
                        fiscal_year=step.get("fiscal_year"),
                    )
                )
            return {"tool": tool, "chunks": [], "metrics": metrics}
        logger.warning("Unknown tool", tool=tool)
        return {"tool": tool, "chunks": [], "metrics": []}
