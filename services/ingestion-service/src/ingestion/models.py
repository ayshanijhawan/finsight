"""Data models for ingestion service."""

from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, Field


class FormType(str, Enum):
    """SEC filing form types we process."""

    FORM_10K = "10-K"
    FORM_10Q = "10-Q"


class FilingMetadata(BaseModel):
    """Metadata for an SEC filing."""

    cik: str = Field(..., description="Central Index Key")
    ticker: str = Field(..., description="Stock ticker symbol")
    company_name: str = Field(..., description="Company name")
    form_type: FormType = Field(..., description="Form type (10-K or 10-Q)")
    filing_date: date = Field(..., description="Filing date")
    accession_number: str = Field(..., description="SEC accession number")
    fiscal_year: int = Field(..., description="Fiscal year")
    fiscal_period: str = Field(..., description="Fiscal period (FY, Q1, Q2, Q3, Q4)")
    filing_url: str = Field(..., description="URL to the filing on SEC EDGAR")
    primary_document: str = Field(..., description="Primary document filename")


class FilingSection(str, Enum):
    """Standard sections in 10-K/10-Q filings."""

    ITEM_1_BUSINESS = "Item 1 - Business"
    ITEM_1A_RISK_FACTORS = "Item 1A - Risk Factors"
    ITEM_1B_UNRESOLVED_COMMENTS = "Item 1B - Unresolved Staff Comments"
    ITEM_2_PROPERTIES = "Item 2 - Properties"
    ITEM_3_LEGAL = "Item 3 - Legal Proceedings"
    ITEM_4_MINE_SAFETY = "Item 4 - Mine Safety Disclosures"
    ITEM_5_MARKET = "Item 5 - Market for Common Equity"
    ITEM_6_RESERVED = "Item 6 - Reserved"
    ITEM_7_MDA = "Item 7 - Management Discussion and Analysis"
    ITEM_7A_MARKET_RISK = "Item 7A - Quantitative and Qualitative Disclosures About Market Risk"
    ITEM_8_FINANCIALS = "Item 8 - Financial Statements"
    ITEM_9_CHANGES = "Item 9 - Changes in and Disagreements with Accountants"
    ITEM_9A_CONTROLS = "Item 9A - Controls and Procedures"
    ITEM_9B_OTHER = "Item 9B - Other Information"
    PART_II = "Part II"
    UNKNOWN = "Unknown Section"


class DocumentChunk(BaseModel):
    """A chunk of a filing document with metadata."""

    id: str = Field(..., description="Unique chunk ID")
    content: str = Field(..., description="Chunk text content")
    embedding: list[float] | None = Field(default=None, description="Embedding vector")

    # Filing metadata
    cik: str = Field(..., description="Company CIK")
    ticker: str = Field(..., description="Stock ticker")
    company_name: str = Field(..., description="Company name")
    form_type: str = Field(..., description="Form type")
    fiscal_year: int = Field(..., description="Fiscal year")
    fiscal_period: str = Field(..., description="Fiscal period")
    filing_date: date = Field(..., description="Filing date")
    filing_url: str = Field(..., description="Filing URL")

    # Chunk metadata
    section: str = Field(..., description="Section name")
    chunk_index: int = Field(..., description="Chunk index within section")
    total_chunks: int = Field(..., description="Total chunks in section")
    start_char: int = Field(..., description="Start character offset in original")
    end_char: int = Field(..., description="End character offset in original")


class XBRLFact(BaseModel):
    """An XBRL financial fact."""

    cik: str = Field(..., description="Company CIK")
    ticker: str = Field(..., description="Stock ticker")
    taxonomy: str = Field(..., description="XBRL taxonomy (e.g., us-gaap)")
    concept: str = Field(..., description="XBRL concept name")
    label: str = Field(..., description="Human-readable label")
    value: float | str = Field(..., description="Fact value")
    unit: str = Field(..., description="Unit (e.g., USD, shares)")
    period_start: date | None = Field(default=None, description="Period start date")
    period_end: date = Field(..., description="Period end date")
    fiscal_year: int = Field(..., description="Fiscal year")
    fiscal_period: str = Field(..., description="Fiscal period")
    form_type: str = Field(..., description="Source form type")
    filed_date: date = Field(..., description="Filing date")
    accession_number: str = Field(..., description="SEC accession number")


class FilingEvent(BaseModel):
    """Event published when a filing is ingested."""

    event_type: str = Field(default="filing.new")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    filing: FilingMetadata
    chunks_count: int = Field(..., description="Number of chunks created")
    xbrl_facts_count: int = Field(..., description="Number of XBRL facts extracted")


class CompanyInfo(BaseModel):
    """Company information from SEC."""

    cik: str
    ticker: str
    name: str
    sic: str = ""
    sic_description: str = ""
    state_of_incorporation: str = ""
    fiscal_year_end: str = ""
