from datetime import date

import pytest

from ingestion.embeddings import HashEmbeddingProvider
from ingestion.models import FilingMetadata, FormType, XBRLFact
from ingestion.pipeline import assign_totals, index_filing, index_xbrl

HTML = """
<html><body>
<p>Item 1A. Risk Factors</p>
<p>Competition in smartphones may materially affect revenue.</p>
<p>Item 7. Management's Discussion and Analysis</p>
<p>Services grew faster than products during the fiscal year.</p>
</body></html>
"""


class FakeDB:
    def __init__(self):
        self.filings = []
        self.chunks = []
        self.facts = []
        self.companies = []

    def upsert_filing(self, filing):
        self.filings.append(filing)

    def replace_chunks(self, filing, chunks):
        self.chunks = list(chunks)
        return len(chunks)

    def upsert_facts(self, facts):
        self.facts.extend(facts)
        return len(facts)

    def upsert_company(self, cik, ticker, name, sic="", sic_description=""):
        self.companies.append((cik, ticker, name))


class FakeSEC:
    def __init__(self):
        self.html = HTML

    async def get_filing_document(self, filing):
        return self.html

    async def get_xbrl_company_facts(self, ticker):
        return [
            XBRLFact(
                cik="0000320193",
                ticker=ticker,
                taxonomy="us-gaap",
                concept="Revenues",
                label="Revenues",
                value=100.0,
                unit="USD",
                period_end=date(2024, 9, 28),
                fiscal_year=2024,
                fiscal_period="FY",
                form_type="10-K",
                filed_date=date(2024, 11, 1),
                accession_number="0000320193-24-000123",
            )
        ]

    async def get_company_info(self, ticker):
        from ingestion.models import CompanyInfo

        return CompanyInfo(cik="0000320193", ticker=ticker, name="Apple Inc.")


def _filing() -> FilingMetadata:
    return FilingMetadata(
        cik="0000320193",
        ticker="AAPL",
        company_name="Apple Inc.",
        form_type=FormType.FORM_10K,
        filing_date=date(2024, 11, 1),
        accession_number="0000320193-24-000123",
        fiscal_year=2024,
        fiscal_period="FY",
        filing_url="https://www.sec.gov/example",
        primary_document="a.htm",
    )


@pytest.mark.asyncio
async def test_index_filing_embeds_and_stores_sections():
    db = FakeDB()
    count = await index_filing(_filing(), FakeSEC(), db, HashEmbeddingProvider(dimension=16))
    assert count == len(db.chunks)
    assert count >= 2
    assert all(chunk.embedding and len(chunk.embedding) == 16 for chunk in db.chunks)
    assert {chunk.section for chunk in db.chunks}


def test_assign_totals_groups_by_section():
    from ingestion.models import DocumentChunk

    chunks = [
        DocumentChunk(
            id="a",
            content="one",
            cik="1",
            ticker="AAPL",
            company_name="Apple",
            form_type="10-K",
            fiscal_year=2024,
            fiscal_period="FY",
            filing_date=date(2024, 11, 1),
            filing_url="https://example",
            section="Item 1A - Risk Factors",
            chunk_index=0,
            total_chunks=-1,
            start_char=0,
            end_char=3,
        ),
        DocumentChunk(
            id="b",
            content="two",
            cik="1",
            ticker="AAPL",
            company_name="Apple",
            form_type="10-K",
            fiscal_year=2024,
            fiscal_period="FY",
            filing_date=date(2024, 11, 1),
            filing_url="https://example",
            section="Item 1A - Risk Factors",
            chunk_index=1,
            total_chunks=-1,
            start_char=4,
            end_char=7,
        ),
    ]
    assign_totals(chunks)
    assert chunks[0].total_chunks == 2


@pytest.mark.asyncio
async def test_index_xbrl():
    db = FakeDB()
    written = await index_xbrl("AAPL", FakeSEC(), db)
    assert written == 1
    assert db.facts[0].concept == "Revenues"
    assert db.companies[0][1] == "AAPL"


def test_schema_rejects_bad_dimension():
    from ingestion.db import schema_sql

    with pytest.raises(ValueError):
        schema_sql(0)
    sql = schema_sql(384)
    assert "vector(384)" in sql
    assert "to_tsvector" in sql
