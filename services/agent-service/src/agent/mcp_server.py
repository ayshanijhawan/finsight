"""MCP server exposing the same tools the LangGraph agent calls.

Run with ``python -m agent.mcp_server``. The SSE transport listens on
``MCP_PORT`` (default 8004) so desktop MCP clients can attach without going
through the API gateway.
"""

import json

from mcp.server.mcpserver import MCPServer

from .config import settings
from .tools import ToolRunner

mcp = MCPServer(
    "finsight",
    instructions="Search SEC filings and read XBRL facts. Numeric tools return structured companyfacts.",
)
_runner = ToolRunner()


@mcp.tool()
async def search_filings(query: str, ticker: str = "", fiscal_year: int = 0) -> str:
    """Search 10-K and 10-Q chunks. Returns JSON hits with filing URL, section, and year."""
    hits = await _runner.retrieval.search(
        query=query,
        tickers=[ticker.upper()] if ticker else None,
        fiscal_years=[fiscal_year] if fiscal_year else None,
    )
    return json.dumps(hits, default=str)


@mcp.tool()
async def get_financial_metric(ticker: str, metric: str, fiscal_year: int = 0) -> str:
    """Look up one XBRL metric for a ticker. Numbers come from companyfacts, not the LLM."""
    rows = _runner.facts.lookup(
        ticker=ticker,
        metric_key=metric,
        fiscal_year=fiscal_year or None,
    )
    return json.dumps(rows, default=str)


@mcp.tool()
async def compare_companies(tickers: str, metric: str, fiscal_year: int) -> str:
    """Compare one XBRL metric. ``tickers`` is comma-separated, for example 'JPM,WFC'."""
    symbols = [part.strip().upper() for part in tickers.split(",") if part.strip()]
    rows = []
    for symbol in symbols:
        rows.extend(_runner.facts.lookup(ticker=symbol, metric_key=metric, fiscal_year=fiscal_year))
    return json.dumps(rows, default=str)


def main() -> None:
    mcp.run(transport="sse", host="0.0.0.0", port=settings.mcp_port)


if __name__ == "__main__":
    main()
