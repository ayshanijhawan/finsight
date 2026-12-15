"""API models for retrieval."""

from datetime import date

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    tickers: list[str] | None = None
    fiscal_years: list[int] | None = None
    form_types: list[str] | None = None
    sections: list[str] | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    candidate_k: int | None = Field(default=None, ge=1, le=100)


class ChunkHit(BaseModel):
    id: str
    content: str
    score: float
    ticker: str
    cik: str
    company_name: str
    form_type: str
    fiscal_year: int
    fiscal_period: str
    filing_date: date
    filing_url: str
    section: str
    chunk_index: int
    accession_number: str


class SearchResponse(BaseModel):
    query: str
    hits: list[ChunkHit]
