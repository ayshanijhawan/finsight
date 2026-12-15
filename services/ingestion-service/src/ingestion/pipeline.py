"""Index a single filing or a company's XBRL facts.

The consumer calls these coroutines. They are also used directly by tests with
fakes injected for the SEC client, database, and embedder.
"""

import asyncio
from collections import defaultdict

import structlog

from .chunker import DocumentChunker
from .models import DocumentChunk, FilingMetadata, XBRLFact
from .parser import FilingParser

logger = structlog.get_logger()


def assign_totals(chunks: list[DocumentChunk]) -> list[DocumentChunk]:
    """Set ``total_chunks`` per section after chunking."""
    counts: dict[str, int] = defaultdict(int)
    for chunk in chunks:
        counts[chunk.section] += 1
    for chunk in chunks:
        chunk.total_chunks = counts[chunk.section]
    return chunks


async def index_filing(filing: FilingMetadata, sec, db, embedder, parser=None, chunker=None) -> int:
    """Fetch, parse, chunk, embed, and upsert one filing. Returns chunk count."""
    parser = parser or FilingParser()
    chunker = chunker or DocumentChunker()

    html = await sec.get_filing_document(filing)
    if not html:
        logger.warning("Empty filing document", accession=filing.accession_number)
        db.upsert_filing(filing)
        return 0

    sections = parser.parse(html)
    chunks: list[DocumentChunk] = []
    for section in sections:
        chunks.extend(list(chunker.chunk_section(section, filing)))
    chunks = assign_totals(chunks)

    if chunks:
        vectors = await embedder.embed([chunk.content for chunk in chunks])
        if len(vectors) != len(chunks):
            raise RuntimeError("Embedder returned a different number of vectors than chunks")
        for chunk, vector in zip(chunks, vectors, strict=True):
            chunk.embedding = vector

    db.upsert_filing(filing)
    written = db.replace_chunks(filing, chunks)
    logger.info(
        "Indexed filing",
        ticker=filing.ticker,
        form=filing.form_type.value,
        fiscal_year=filing.fiscal_year,
        chunks=written,
        sections=len(sections),
    )
    return written


async def index_xbrl(ticker: str, sec, db) -> int:
    """Fetch companyfacts and upsert XBRL rows. Returns the number of facts."""
    facts: list[XBRLFact] = await sec.get_xbrl_company_facts(ticker)
    if not facts:
        logger.warning("No XBRL facts", ticker=ticker)
        return 0
    info = await sec.get_company_info(ticker)
    if info:
        db.upsert_company(info.cik, info.ticker, info.name, info.sic, info.sic_description)
    written = db.upsert_facts(facts)
    logger.info("Indexed XBRL facts", ticker=ticker, facts=written)
    return written


def run_async(coro):
    """Run a coroutine from the synchronous Kafka consumer thread."""
    return asyncio.run(coro)
