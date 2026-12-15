-- FinSight warehouse. Embedding column is vector(384), matching bge-small and the
-- hash embedder used by the default compose file. If you switch to
-- text-embedding-3-small (1536), recreate the volume and change this column
-- before the first ingest. The ingestion service refuses to start on a mismatch.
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
    embedding vector(384),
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
CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);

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
