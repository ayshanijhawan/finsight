"""HTTP API: health, readiness, and backfill.

The process also hosts the Kafka consumer, so a ``filing.new`` event published
by ``POST /backfill`` is indexed by this same service.
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import date

import structlog
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .config import settings
from .db import Database
from .embeddings import get_embedding_provider
from .events import EventBus
from .models import FormType
from .sec_client import SECClient
from .telemetry import setup_telemetry
from .worker import IndexingWorker

logger = structlog.get_logger()

db = Database(settings.database_url, settings.embedding_dimension)
bus = EventBus()
worker: IndexingWorker | None = None
_ready = False
_backfill_task: asyncio.Task | None = None


def _split_csv(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


class BackfillRequest(BaseModel):
    tickers: list[str] = Field(default_factory=lambda: _split_csv(settings.seed_tickers))
    years: int = Field(default=settings.seed_years, ge=1, le=10)
    forms: list[str] = Field(default_factory=lambda: _split_csv(settings.seed_forms))
    limit_per_company: int = Field(default=settings.max_filings_per_company, ge=1, le=40)


class BackfillResponse(BaseModel):
    published_filings: int
    published_xbrl: int
    tickers: list[str]


def _parse_forms(forms: list[str]) -> list[FormType]:
    parsed: list[FormType] = []
    for form in forms:
        try:
            parsed.append(FormType(form))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Unsupported form {form}") from exc
    return parsed


async def run_backfill(request: BackfillRequest) -> BackfillResponse:
    """Publish seed events. Indexing happens asynchronously in the consumer."""
    sec = SECClient()
    published_filings = 0
    published_xbrl = 0
    start = date(date.today().year - request.years, 1, 1)
    form_types = _parse_forms(request.forms)
    try:
        for ticker in request.tickers:
            symbol = ticker.upper().strip()
            filings = await sec.get_filings(
                symbol,
                form_types=form_types,
                start_date=start,
                limit=request.limit_per_company,
            )
            for filing in filings:
                bus.publish_filing(filing)
                published_filings += 1
            info = await sec.get_company_info(symbol)
            if info:
                bus.publish_xbrl(info.ticker, info.cik)
                published_xbrl += 1
            logger.info("Queued company", ticker=symbol, filings=len(filings))
    finally:
        await sec.close()
    return BackfillResponse(
        published_filings=published_filings,
        published_xbrl=published_xbrl,
        tickers=[t.upper() for t in request.tickers],
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    global worker, _ready, _backfill_task
    setup_telemetry("ingestion-service")
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app)
    except Exception as exc:
        logger.info("FastAPI instrumentation skipped", error=str(exc))

    db.ensure_schema()
    bus.ensure_topic()
    embedder = get_embedding_provider()
    worker = IndexingWorker(db, embedder)
    bus.start_consumer(worker.handle)
    _ready = True
    if settings.backfill_on_start:
        _backfill_task = asyncio.create_task(run_backfill(BackfillRequest()))
    try:
        yield
    finally:
        _ready = False
        bus.stop()
        if worker:
            await worker.aclose()
        db.close()


app = FastAPI(title="FinSight Ingestion", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "ingestion"}


@app.get("/ready")
def ready() -> dict:
    if not _ready or not db.ping():
        raise HTTPException(status_code=503, detail="not ready")
    return {"status": "ready", "consumer": bus.started, "counts": db.counts()}


@app.post("/backfill", response_model=BackfillResponse)
async def backfill(request: BackfillRequest | None = None) -> BackfillResponse:
    if not _ready:
        raise HTTPException(status_code=503, detail="consumer not ready")
    return await run_backfill(request or BackfillRequest())


@app.get("/stats")
def stats() -> dict:
    return db.counts()
