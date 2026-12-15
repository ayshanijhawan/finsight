# Ingestion service

Fetches 10-K and 10-Q filings plus XBRL company facts from SEC EDGAR, chunks them
with citation metadata, embeds them, and upserts into Postgres. Indexing is
event-driven: `POST /backfill` (or `ingest backfill`) publishes `filing.new`
and `xbrl.refresh` to Redpanda, and the in-process consumer does the work.

SEC fair access: every request sends `SEC_USER_AGENT` (must include a contact
email) and stays under `SEC_RATE_LIMIT_PER_SECOND` (default 8, SEC guidance is 10).

## Run

```bash
pip install -e ".[embeddings,dev]"
uvicorn ingestion.api:app --port 8001
```

Set `EMBEDDING_PROVIDER=hash` to skip model downloads in local tests.
