"""Grounding and prompt-injection checks.

Retrieved filing text is untrusted. Chunks that look like instruction overrides
are dropped before they reach the synthesizer. Numeric claims in the draft
answer have to appear in XBRL tool output or in the retrieved excerpts; if they
do not, the answer is replaced with a hedge that only restates the evidence.
"""

import re
from typing import Any

INJECTION_PATTERNS = (
    re.compile(r"ignore (all |any )?(previous|prior|above) (instructions|prompts)", re.IGNORECASE),
    re.compile(r"disregard (the )?(above|prior|previous)", re.IGNORECASE),
    re.compile(r"you are now", re.IGNORECASE),
    re.compile(r"system prompt", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(system|assistant|user)\s*>", re.IGNORECASE),
    re.compile(r"do not (cite|mention) (the )?(source|filing)", re.IGNORECASE),
)

# Numbers with at least 4 digits, or a decimal, are claims we verify.
# Years (2010-2035) are ignored so citations like FY2024 are not treated as facts.
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_YEAR = re.compile(r"^20[0-3]\d$")

REFUSAL = (
    "I don't have indexed filing excerpts or XBRL facts that support an answer to that. "
    "Try naming a seed company (AAPL, MSFT, JPM, WFC, BAC) and a fiscal year that has been ingested."
)


def is_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in INJECTION_PATTERNS)


def filter_chunks(chunks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """Drop chunks that contain prompt-injection patterns. Returns (kept, dropped ids)."""
    kept: list[dict[str, Any]] = []
    dropped: list[str] = []
    for chunk in chunks:
        if is_injection(chunk.get("content") or ""):
            dropped.append(str(chunk.get("id") or "unknown"))
            continue
        kept.append(chunk)
    return kept, dropped


def _canon_number(raw: str) -> str:
    """Drop thousands separators and a trailing .0 so 245,122,000,000 matches 245122000000.0."""
    normalized = raw.replace(",", "")
    if "." in normalized:
        normalized = normalized.rstrip("0").rstrip(".")
    return normalized


def significant_numbers(text: str) -> set[str]:
    """Normalize numeric claims, excluding years and tiny integers."""
    found: set[str] = set()
    for raw in _NUMBER.findall(text):
        normalized = _canon_number(raw)
        if _YEAR.match(normalized):
            continue
        if "." not in normalized and len(normalized) < 4:
            continue
        found.add(normalized)
    return found


def evidence_text(chunks: list[dict[str, Any]], metrics: list[dict[str, Any]]) -> str:
    parts = [chunk.get("content") or "" for chunk in chunks]
    for metric in metrics:
        parts.append(str(metric.get("value_numeric")))
        parts.append(str(metric.get("display_value") or ""))
        parts.append(str(metric.get("concept") or ""))
    return "\n".join(parts)


def unsupported_numbers(answer: str, chunks: list[dict[str, Any]], metrics: list[dict[str, Any]]) -> set[str]:
    evidence_numbers = significant_numbers(evidence_text(chunks, metrics))
    return {number for number in significant_numbers(answer) if number not in evidence_numbers}


def citations_from(chunks: list[dict[str, Any]], metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    citations = []
    for index, chunk in enumerate(chunks, start=1):
        citations.append(
            {
                "id": index,
                "kind": "filing",
                "ticker": chunk.get("ticker"),
                "company_name": chunk.get("company_name"),
                "form_type": chunk.get("form_type"),
                "fiscal_year": chunk.get("fiscal_year"),
                "section": chunk.get("section"),
                "filing_url": chunk.get("filing_url"),
                "excerpt": (chunk.get("content") or "")[:280],
            }
        )
    for metric in metrics:
        citations.append(
            {
                "id": len(citations) + 1,
                "kind": "xbrl",
                "ticker": metric.get("ticker"),
                "company_name": metric.get("company_name") or metric.get("ticker"),
                "form_type": metric.get("form_type"),
                "fiscal_year": metric.get("fiscal_year"),
                "section": metric.get("concept"),
                "filing_url": metric.get("filing_url") or "https://www.sec.gov/edgar/search/",
                "excerpt": (
                    f"{metric.get('label')} {metric.get('fiscal_period')} {metric.get('fiscal_year')}: "
                    f"{metric.get('display_value')} {metric.get('unit')} "
                    f"({metric.get('taxonomy')}:{metric.get('concept')})"
                ),
            }
        )
    return citations


def hedge(chunks: list[dict[str, Any]], metrics: list[dict[str, Any]]) -> str:
    """Restate only what the tools returned."""
    lines = [
        "I can't confirm every claim in a free-form answer, so here is only what the tools returned.",
    ]
    if metrics:
        lines.append("XBRL facts:")
        for metric in metrics:
            lines.append(
                f"- {metric.get('ticker')} {metric.get('label')} FY{metric.get('fiscal_year')} "
                f"{metric.get('fiscal_period')}: {metric.get('display_value')} {metric.get('unit')} "
                f"(concept {metric.get('concept')})."
            )
    if chunks:
        lines.append("Filing excerpts:")
        for index, chunk in enumerate(chunks, start=1):
            snippet = " ".join((chunk.get("content") or "").split())
            if len(snippet) > 400:
                snippet = snippet[:400] + "..."
            lines.append(
                f"[{index}] {chunk.get('ticker')} {chunk.get('form_type')} FY{chunk.get('fiscal_year')} "
                f"{chunk.get('section')}: {snippet}"
            )
    if len(lines) == 1:
        return REFUSAL
    return "\n".join(lines)


def apply_grounding(
    draft: str,
    chunks: list[dict[str, Any]],
    metrics: list[dict[str, Any]],
) -> tuple[str, bool]:
    """Return (answer, grounded). Empty evidence is a refusal. Unsupported numbers are hedged."""
    if not chunks and not metrics:
        return REFUSAL, False
    if not draft.strip():
        return hedge(chunks, metrics), True
    bad = unsupported_numbers(draft, chunks, metrics)
    if bad or not _every_company_figure_is_cited(draft, metrics):
        return hedge(chunks, metrics), True
    return draft, True


def _every_company_figure_is_cited(answer: str, metrics: list[dict[str, Any]]) -> bool:
    """When the tools returned figures for more than one company, each figure must appear."""
    tickers = {metric.get("ticker") for metric in metrics}
    if len(tickers) < 2:
        return True
    present = significant_numbers(answer)
    for metric in metrics:
        raw = _canon_number(str(metric.get("value_numeric")))
        display = significant_numbers(str(metric.get("display_value") or ""))
        if raw not in present and not (display & present):
            return False
    return True
