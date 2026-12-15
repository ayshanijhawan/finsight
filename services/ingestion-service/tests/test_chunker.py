from datetime import date

from ingestion.chunker import DocumentChunker
from ingestion.models import FilingMetadata, FilingSection, FormType
from ingestion.parser import ParsedSection

FILING = FilingMetadata(
    cik="0000320193",
    ticker="AAPL",
    company_name="Apple Inc.",
    form_type=FormType.FORM_10K,
    filing_date=date(2024, 11, 1),
    accession_number="0000320193-24-000123",
    fiscal_year=2024,
    fiscal_period="FY",
    filing_url="https://www.sec.gov/Archives/edgar/data/320193/example.htm",
    primary_document="aapl-20240928.htm",
)


def test_chunker_splits_long_section_and_keeps_metadata():
    paragraph = "Supply chain concentration remains a material risk for hardware margins. " * 80
    section = ParsedSection(
        section=FilingSection.ITEM_1A_RISK_FACTORS,
        title="Item 1A. Risk Factors",
        content=paragraph,
        start_pos=0,
        end_pos=len(paragraph),
    )
    chunker = DocumentChunker(chunk_size=80, chunk_overlap=10)
    chunks = list(chunker.chunk_section(section, FILING))
    assert len(chunks) > 1
    assert all(c.ticker == "AAPL" for c in chunks)
    assert all(c.section == FilingSection.ITEM_1A_RISK_FACTORS.value for c in chunks)
    assert all(c.fiscal_year == 2024 for c in chunks)
    assert len({c.id for c in chunks}) == len(chunks)


def test_short_section_is_one_chunk():
    section = ParsedSection(
        section=FilingSection.ITEM_7_MDA,
        title="Item 7",
        content="Services revenue grew. Gross margin expanded.",
        start_pos=0,
        end_pos=10,
    )
    chunks = list(DocumentChunker().chunk_section(section, FILING))
    assert len(chunks) == 1
    assert "Gross margin" in chunks[0].content
