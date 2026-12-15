"""Postgres + pgvector persistence for filings, chunks, and XBRL facts."""

from datetime import datetime

import psycopg
import structlog
from pgvector.psycopg import register_vector

from .models import DocumentChunk, FilingMetadata, XBRLFact

logger = structlog.get_logger()


def schema_sql(dimension: int) -> str:
    """DDL for the FinSight warehouse. Dimension must match the embedding model."""
    if dimension <= 0 or dimension > 4096:
        raise ValueError(f"Invalid embedding dimension: {dimension}")
    return f"""
    CREATE EXTENSION IF NOT EXISTS vector;

    CREATE TABLE IF NOT EXISTS companies (
        cik TEXT PRIMARY KEY,
        ticker TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        sic TEXT DEFAULT '',
        sic_description TEXT DEFAULT '',
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    CREATE TABLE IF NOT EXISTS filings (
        accession_number TEXT PRIMARY KEY,
        cik TEXT NOT NULL,
        ticker TEXT NOT NULL,
        company_name TEXT NOT NULL,
        form_type TEXT NOT NULL,
        filing_date DATE NOT NULL,
        fiscal_year INT NOT NULL,
        fiscal_period TEXT NOT NULL,
        filing_url TEXT NOT NULL,
        primary_document TEXT NOT NULL,
        indexed_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    CREATE TABLE IF NOT EXISTS chunks (
        id TEXT PRIMARY KEY,
        accession_number TEXT NOT NULL,
        content TEXT NOT NULL,
        embedding vector({dimension}),
        cik TEXT NOT NULL,
        ticker TEXT NOT NULL,
        company_name TEXT NOT NULL,
        form_type TEXT NOT NULL,
        fiscal_year INT NOT NULL,
        fiscal_period TEXT NOT NULL,
        filing_date DATE NOT NULL,
        filing_url TEXT NOT NULL,
        section TEXT NOT NULL,
        chunk_index INT NOT NULL,
        start_char INT NOT NULL DEFAULT 0,
        end_char INT NOT NULL DEFAULT 0,
        tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
    );

    CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (tsv);
    CREATE INDEX IF NOT EXISTS chunks_meta_idx ON chunks (ticker, fiscal_year, form_type);
    CREATE INDEX IF NOT EXISTS chunks_section_idx ON chunks (section);

    CREATE TABLE IF NOT EXISTS xbrl_facts (
        id BIGSERIAL PRIMARY KEY,
        cik TEXT NOT NULL,
        ticker TEXT NOT NULL,
        taxonomy TEXT NOT NULL,
        concept TEXT NOT NULL,
        label TEXT NOT NULL,
        value_numeric DOUBLE PRECISION,
        value_text TEXT,
        unit TEXT NOT NULL,
        period_start DATE,
        period_end DATE NOT NULL,
        fiscal_year INT NOT NULL,
        fiscal_period TEXT NOT NULL,
        form_type TEXT NOT NULL,
        filed_date DATE NOT NULL,
        accession_number TEXT NOT NULL DEFAULT '',
        UNIQUE (cik, concept, unit, period_end, fiscal_period, accession_number)
    );

    CREATE INDEX IF NOT EXISTS xbrl_lookup_idx
        ON xbrl_facts (ticker, concept, fiscal_year, fiscal_period);
    """


class Database:
    """Thin synchronous repository. The Kafka consumer calls it from one thread."""

    def __init__(self, database_url: str, dimension: int):
        self.database_url = database_url
        self.dimension = dimension
        self._conn: psycopg.Connection | None = None

    def connect(self) -> None:
        if self._conn is None or self._conn.closed:
            self._conn = psycopg.connect(self.database_url, autocommit=False)
            register_vector(self._conn)

    def close(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.close()

    @property
    def conn(self) -> psycopg.Connection:
        self.connect()
        assert self._conn is not None
        return self._conn

    def ensure_schema(self) -> None:
        """Create tables. If ``chunks.embedding`` already has a different dimension, raise."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT a.atttypmod
                FROM pg_attribute a
                JOIN pg_class c ON c.oid = a.attrelid
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE c.relname = 'chunks' AND a.attname = 'embedding' AND n.nspname = 'public'
                """
            )
            row = cur.fetchone()
            if row and row[0] and row[0] > 0 and int(row[0]) != self.dimension:
                raise RuntimeError(
                    f"chunks.embedding is vector({row[0]}) but EMBEDDING_DIMENSION={self.dimension}. "
                    "Drop the volume or align the dimension before indexing."
                )
            cur.execute(schema_sql(self.dimension))
            cur.execute(
                """
                SELECT indexname FROM pg_indexes
                WHERE tablename = 'chunks' AND indexname = 'chunks_embedding_idx'
                """
            )
            if cur.fetchone() is None:
                cur.execute(
                    """
                    CREATE INDEX chunks_embedding_idx
                    ON chunks USING hnsw (embedding vector_cosine_ops)
                    """
                )
        self.conn.commit()
        logger.info("Schema ready", dimension=self.dimension)

    def ping(self) -> bool:
        try:
            with self.conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            self.conn.commit()
            return True
        except Exception as exc:
            logger.warning("Database ping failed", error=str(exc))
            try:
                self.conn.rollback()
            except Exception:
                self._conn = None
            return False

    def upsert_company(self, cik: str, ticker: str, name: str, sic: str = "", sic_description: str = "") -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO companies (cik, ticker, name, sic, sic_description, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (cik) DO UPDATE
                SET ticker = EXCLUDED.ticker,
                    name = EXCLUDED.name,
                    sic = EXCLUDED.sic,
                    sic_description = EXCLUDED.sic_description,
                    updated_at = EXCLUDED.updated_at
                """,
                (cik, ticker, name, sic, sic_description, datetime.utcnow()),
            )
        self.conn.commit()

    def upsert_filing(self, filing: FilingMetadata) -> None:
        self.upsert_company(filing.cik, filing.ticker, filing.company_name)
        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO filings (
                    accession_number, cik, ticker, company_name, form_type, filing_date,
                    fiscal_year, fiscal_period, filing_url, primary_document, indexed_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (accession_number) DO UPDATE
                SET filing_url = EXCLUDED.filing_url,
                    indexed_at = EXCLUDED.indexed_at
                """,
                (
                    filing.accession_number,
                    filing.cik,
                    filing.ticker,
                    filing.company_name,
                    filing.form_type.value,
                    filing.filing_date,
                    filing.fiscal_year,
                    filing.fiscal_period,
                    filing.filing_url,
                    filing.primary_document,
                    datetime.utcnow(),
                ),
            )
        self.conn.commit()

    def replace_chunks(self, filing: FilingMetadata, chunks: list[DocumentChunk]) -> int:
        """Replace all chunks for a filing so re-indexing is idempotent."""
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM chunks WHERE accession_number = %s", (filing.accession_number,))
            for chunk in chunks:
                if chunk.embedding is not None and len(chunk.embedding) != self.dimension:
                    raise ValueError(
                        f"Chunk {chunk.id} has dim {len(chunk.embedding)}; expected {self.dimension}"
                    )
                cur.execute(
                    """
                    INSERT INTO chunks (
                        id, accession_number, content, embedding, cik, ticker, company_name,
                        form_type, fiscal_year, fiscal_period, filing_date, filing_url,
                        section, chunk_index, start_char, end_char
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        chunk.id,
                        filing.accession_number,
                        chunk.content,
                        chunk.embedding,
                        chunk.cik,
                        chunk.ticker,
                        chunk.company_name,
                        chunk.form_type,
                        chunk.fiscal_year,
                        chunk.fiscal_period,
                        chunk.filing_date,
                        chunk.filing_url,
                        chunk.section,
                        chunk.chunk_index,
                        chunk.start_char,
                        chunk.end_char,
                    ),
                )
        self.conn.commit()
        return len(chunks)

    def upsert_facts(self, facts: list[XBRLFact]) -> int:
        written = 0
        with self.conn.cursor() as cur:
            for fact in facts:
                numeric, text = _split_value(fact.value)
                cur.execute(
                    """
                    INSERT INTO xbrl_facts (
                        cik, ticker, taxonomy, concept, label, value_numeric, value_text,
                        unit, period_start, period_end, fiscal_year, fiscal_period,
                        form_type, filed_date, accession_number
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (cik, concept, unit, period_end, fiscal_period, accession_number)
                    DO UPDATE SET
                        value_numeric = EXCLUDED.value_numeric,
                        value_text = EXCLUDED.value_text,
                        label = EXCLUDED.label,
                        ticker = EXCLUDED.ticker,
                        fiscal_year = EXCLUDED.fiscal_year,
                        form_type = EXCLUDED.form_type,
                        filed_date = EXCLUDED.filed_date
                    """,
                    (
                        fact.cik,
                        fact.ticker,
                        fact.taxonomy,
                        fact.concept,
                        fact.label,
                        numeric,
                        text,
                        fact.unit,
                        fact.period_start,
                        fact.period_end,
                        fact.fiscal_year,
                        fact.fiscal_period,
                        fact.form_type,
                        fact.filed_date,
                        fact.accession_number,
                    ),
                )
                written += 1
        self.conn.commit()
        return written

    def counts(self) -> dict[str, int]:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    (SELECT count(*) FROM filings),
                    (SELECT count(*) FROM chunks),
                    (SELECT count(*) FROM xbrl_facts)
                """
            )
            filings, chunks, facts = cur.fetchone()
        self.conn.commit()
        return {"filings": filings, "chunks": chunks, "xbrl_facts": facts}


def _split_value(value: float | str | int) -> tuple[float | None, str | None]:
    if isinstance(value, bool):
        return None, str(value)
    if isinstance(value, (int, float)):
        return float(value), None
    try:
        return float(value), None
    except (TypeError, ValueError):
        return None, str(value)
