"""SEC filing document parser."""

import re
import warnings
from dataclasses import dataclass

import structlog
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

from .models import FilingSection

logger = structlog.get_logger()
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)


@dataclass
class ParsedSection:
    """A parsed section from a filing."""

    section: FilingSection
    title: str
    content: str
    start_pos: int
    end_pos: int


# A line that is only an item heading. Filings repeat these in the table of contents.
_ITEM_HEADING = re.compile(r"(?im)^[ \t]*item\s+(\d+[a-z]?)\b[.\s:\-—]*([^\n]*)")
_TOC_LINE = re.compile(r"(?:\.{2,}|\s)\s*\d{1,4}\s*$")


def _classify_item(number: str, title: str) -> FilingSection | None:
    """Map an Item number plus its title to a section we index.

    10-K and 10-Q reuse item numbers for different topics, so the title decides.
    """
    n = number.lower()
    t = title.lower()
    if n == "1a":
        return FilingSection.ITEM_1A_RISK_FACTORS
    if n == "1" and "business" in t:
        return FilingSection.ITEM_1_BUSINESS
    if n == "1" and "financial" in t:
        return FilingSection.ITEM_8_FINANCIALS
    if n in {"7", "2"} and "management" in t and "discussion" in t:
        return FilingSection.ITEM_7_MDA
    if n == "8" and "financial" in t:
        return FilingSection.ITEM_8_FINANCIALS
    if n in {"7a", "3"} and ("quantitative" in t or "market risk" in t):
        return FilingSection.ITEM_7A_MARKET_RISK
    if n in {"9a", "4"} and "control" in t:
        return FilingSection.ITEM_9A_CONTROLS
    if n == "2" and "propert" in t:
        return FilingSection.ITEM_2_PROPERTIES
    if n == "3" and "legal" in t:
        return FilingSection.ITEM_3_LEGAL
    return None


class FilingParser:
    """Parser for SEC 10-K and 10-Q filings."""

    def parse(self, html_content: str) -> list[ParsedSection]:
        """Parse HTML filing into sections."""
        soup = BeautifulSoup(html_content, "lxml")

        for tag in soup(["script", "style", "meta", "link"]):
            tag.decompose()

        text = soup.get_text(separator="\n", strip=True)
        text = self._clean_text(text)
        # EDGAR often puts the item number and the title on separate lines.
        text = re.sub(r"(?i)(item\s+\d+[a-z]?)\s*\.?\s*\n+\s*", r"\1. ", text)

        sections = self._find_sections(text)

        if not sections:
            logger.warning("No sections found, returning full document")
            sections = [
                ParsedSection(
                    section=FilingSection.UNKNOWN,
                    title="Full Document",
                    content=text,
                    start_pos=0,
                    end_pos=len(text),
                )
            ]

        return sections

    def _clean_text(self, text: str) -> str:
        """Clean extracted text."""
        text = re.sub(r"\n\s*\n+", "\n\n", text)
        text = re.sub(r"[^\S\n]+", " ", text)
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
        lines = [line.strip() for line in text.split("\n")]
        text = "\n".join(lines)

        return text

    def _find_sections(self, text: str) -> list[ParsedSection]:
        """Find section boundaries in text.

        The table of contents repeats every item heading with a trailing page
        number, so those lines are ignored. Each kept section runs until the
        next real Item heading, and when a heading appears more than once the
        longest span wins (the body, not a one-line cross reference).
        """
        headings: list[tuple[int, int, str, FilingSection | None]] = []
        for match in _ITEM_HEADING.finditer(text):
            line_end = text.find("\n", match.end())
            if line_end == -1:
                line_end = len(text)
            line = text[match.start() : line_end].strip()
            if len(line) > 220 or _TOC_LINE.search(line):
                continue
            section = _classify_item(match.group(1), match.group(2))
            headings.append((match.start(), line_end, line, section))

        best: dict[FilingSection, tuple[int, int, str, str]] = {}
        for i, (start, _line_end, title, section) in enumerate(headings):
            if section is None:
                continue
            end = headings[i + 1][0] if i + 1 < len(headings) else len(text)
            content = text[start:end].strip()
            if len(content) <= 40:
                continue
            current = best.get(section)
            if current is None or len(content) > len(current[3]):
                best[section] = (start, end, title, content)

        sections = []
        for section, (start, end, title, content) in sorted(best.items(), key=lambda item: item[1][0]):
            sections.append(
                ParsedSection(
                    section=section,
                    title=title,
                    content=content,
                    start_pos=start,
                    end_pos=end,
                )
            )
        return sections

    def extract_tables(self, html_content: str) -> list[dict]:
        """Extract tables from HTML filing."""
        soup = BeautifulSoup(html_content, "lxml")
        tables = []

        for table in soup.find_all("table"):
            rows = []
            for tr in table.find_all("tr"):
                cells = []
                for td in tr.find_all(["td", "th"]):
                    cells.append(td.get_text(strip=True))
                if cells:
                    rows.append(cells)

            if rows and len(rows) > 1:
                tables.append(
                    {
                        "headers": rows[0] if rows else [],
                        "rows": rows[1:] if len(rows) > 1 else [],
                        "raw_html": str(table),
                    }
                )

        return tables
