"""SEC filing document parser."""

import re
from dataclasses import dataclass

import structlog
from bs4 import BeautifulSoup

from .models import FilingSection

logger = structlog.get_logger()


@dataclass
class ParsedSection:
    """A parsed section from a filing."""

    section: FilingSection
    title: str
    content: str
    start_pos: int
    end_pos: int


class FilingParser:
    """Parser for SEC 10-K and 10-Q filings."""

    SECTION_PATTERNS = {
        FilingSection.ITEM_1A_RISK_FACTORS: [
            r"item\s*1a[\.\s\-—:]+\s*risk\s*factors",
            r"risk\s*factors",
        ],
        FilingSection.ITEM_7_MDA: [
            r"item\s*7[\.\s\-—:]+\s*management['']?s?\s*discussion",
            r"management['']?s?\s*discussion\s*and\s*analysis",
            r"md\s*&\s*a",
        ],
        FilingSection.ITEM_1_BUSINESS: [
            r"item\s*1[\.\s\-—:]+\s*business(?!\s*and\s*risk)",
            r"^business$",
        ],
        FilingSection.ITEM_8_FINANCIALS: [
            r"item\s*8[\.\s\-—:]+\s*financial\s*statements",
            r"consolidated\s*financial\s*statements",
        ],
        FilingSection.ITEM_7A_MARKET_RISK: [
            r"item\s*7a[\.\s\-—:]+\s*quantitative",
            r"quantitative\s*and\s*qualitative\s*disclosures",
        ],
        FilingSection.ITEM_9A_CONTROLS: [
            r"item\s*9a[\.\s\-—:]+\s*controls",
            r"controls\s*and\s*procedures",
        ],
        FilingSection.ITEM_2_PROPERTIES: [
            r"item\s*2[\.\s\-—:]+\s*properties",
        ],
        FilingSection.ITEM_3_LEGAL: [
            r"item\s*3[\.\s\-—:]+\s*legal",
            r"legal\s*proceedings",
        ],
    }

    def __init__(self):
        self._compiled_patterns = {
            section: [re.compile(p, re.IGNORECASE) for p in patterns]
            for section, patterns in self.SECTION_PATTERNS.items()
        }

    def parse(self, html_content: str) -> list[ParsedSection]:
        """Parse HTML filing into sections."""
        soup = BeautifulSoup(html_content, "lxml")

        for tag in soup(["script", "style", "meta", "link"]):
            tag.decompose()

        text = soup.get_text(separator="\n", strip=True)
        text = self._clean_text(text)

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
        """Find section boundaries in text."""
        section_starts: list[tuple[int, FilingSection, str]] = []

        for section, patterns in self._compiled_patterns.items():
            for pattern in patterns:
                for match in pattern.finditer(text):
                    line_start = text.rfind("\n", 0, match.start())
                    line_end = text.find("\n", match.end())
                    if line_end == -1:
                        line_end = len(text)

                    title = text[line_start + 1 : line_end].strip()

                    if len(title) < 200:
                        section_starts.append((match.start(), section, title))
                        break

        section_starts.sort(key=lambda x: x[0])

        seen_sections = set()
        unique_starts = []
        for start, section, title in section_starts:
            if section not in seen_sections:
                unique_starts.append((start, section, title))
                seen_sections.add(section)

        sections = []
        for i, (start, section, title) in enumerate(unique_starts):
            if i + 1 < len(unique_starts):
                end = unique_starts[i + 1][0]
            else:
                end = len(text)

            content = text[start:end].strip()

            # Drop heading-only matches. Real sections are longer than a title line.
            if len(content) > 40:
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
