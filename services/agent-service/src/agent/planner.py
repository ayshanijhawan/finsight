"""Turn a question into an ordered tool plan.

The cheap model is asked for a JSON plan when ``PLANNER_MODE=llm``. If that
call fails or returns something we cannot execute, the heuristic planner is
the source of truth. The heuristic is also what unit tests and CI run.
"""

import json
import re
from typing import Any

COMPANY_ALIASES = {
    "apple": "AAPL",
    "aapl": "AAPL",
    "microsoft": "MSFT",
    "msft": "MSFT",
    "jpmorgan chase": "JPM",
    "jp morgan": "JPM",
    "jpmorgan": "JPM",
    "jpm": "JPM",
    "wells fargo": "WFC",
    "wfc": "WFC",
    "bank of america": "BAC",
    "bofa": "BAC",
    "bac": "BAC",
}

_YEAR = re.compile(r"\b(?:fy\s*)?(20\d{2})\b", re.IGNORECASE)
_COMPARE = re.compile(r"\b(compare|comparison|versus|vs\.?|difference between)\b", re.IGNORECASE)


def extract_tickers(question: str, explicit: list[str] | None = None) -> list[str]:
    """Tickers in the order they appear. Longer aliases win when they share a start index."""
    found: list[str] = []
    if explicit:
        found.extend(ticker.upper() for ticker in explicit)
    lowered = question.lower()
    hits: list[tuple[int, int, str]] = []
    for alias, ticker in COMPANY_ALIASES.items():
        index = lowered.find(alias)
        if index >= 0:
            hits.append((index, -len(alias), ticker))
    for _, _, ticker in sorted(hits):
        if ticker not in found:
            found.append(ticker)
    return found


def extract_years(question: str, explicit: list[int] | None = None) -> list[int]:
    years = list(explicit or [])
    for match in _YEAR.findall(question):
        year = int(match)
        if year not in years:
            years.append(year)
    return years


def heuristic_plan(question: str, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    """Rule-based plan. Numeric questions go to XBRL tools; narrative questions search filings."""
    from .metrics_catalog import match_metric

    filters = filters or {}
    tickers = extract_tickers(question, filters.get("tickers"))
    years = extract_years(question, filters.get("fiscal_years"))
    metric = match_metric(question)
    compare = bool(_COMPARE.search(question)) or (metric is not None and len(tickers) >= 2)
    steps: list[dict[str, Any]] = []

    if metric and compare and len(tickers) >= 2:
        steps.append(
            {
                "tool": "compare_companies",
                "tickers": tickers,
                "metric": metric.key,
                "fiscal_year": years[0] if years else None,
            }
        )
    elif metric and tickers:
        for ticker in tickers:
            for year in years or [None]:
                steps.append(
                    {
                        "tool": "get_financial_metric",
                        "ticker": ticker,
                        "metric": metric.key,
                        "fiscal_year": year,
                    }
                )

    # Narrative questions, and "how did X change" comparisons, also search the filings.
    narrative_pattern = r"\b(risk|change|changed|mda|md&a|describe|why|discuss)\b"
    narrative = metric is None or bool(re.search(narrative_pattern, question, re.I))
    if narrative or not steps:
        steps.append(
            {
                "tool": "search_filings",
                "query": question,
                "tickers": tickers or None,
                "fiscal_years": years or None,
            }
        )

    return {
        "source": "heuristic",
        "tickers": tickers,
        "fiscal_years": years,
        "metric": metric.key if metric else None,
        "steps": steps,
    }


def parse_llm_plan(raw: str, question: str, filters: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Accept a JSON object with a ``steps`` list. Anything else is rejected."""
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return None
    try:
        payload = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    steps = payload.get("steps")
    if not isinstance(steps, list) or not steps:
        return None
    allowed = {"search_filings", "get_financial_metric", "compare_companies"}
    cleaned = []
    for step in steps:
        if not isinstance(step, dict) or step.get("tool") not in allowed:
            return None
        cleaned.append(step)
    fallback = heuristic_plan(question, filters)
    return {
        "source": "llm",
        "tickers": payload.get("tickers") or fallback["tickers"],
        "fiscal_years": payload.get("fiscal_years") or fallback["fiscal_years"],
        "metric": payload.get("metric") or fallback["metric"],
        "steps": cleaned,
    }


PLANNER_SYSTEM = """You plan tool calls for a financial research agent. Reply with JSON only.
Tools:
- search_filings: narrative questions (risk factors, MD&A). Args: query, tickers, fiscal_years.
- get_financial_metric: one company's numeric fact. Args: ticker, metric, fiscal_year.
  Metrics: revenue, net_income, provision_for_credit_losses, total_assets, total_deposits,
  eps_diluted, gross_profit, operating_income, stockholders_equity, cash.
- compare_companies: one metric across tickers. Args: tickers, metric, fiscal_year.
Never invent numbers. Use a metric tool whenever the user asks for a figure.
Schema: {"steps": [{"tool": "...", ...}]}
"""
