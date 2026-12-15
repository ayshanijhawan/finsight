"""Hybrid search HTTP API."""

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, HTTPException

from .config import settings
from .embeddings import QueryEmbedder
from .models import SearchRequest, SearchResponse
from .search import Searcher
from .telemetry import setup_telemetry

logger = structlog.get_logger()

searcher = Searcher()
embedder = QueryEmbedder()


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_telemetry("retrieval-service")
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app)
    except Exception as exc:
        logger.info("FastAPI instrumentation skipped", error=str(exc))
    yield
    searcher.close()


app = FastAPI(title="FinSight Retrieval", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "retrieval", "reranker": settings.reranker_provider}


@app.get("/ready")
def ready() -> dict:
    if not searcher.ping():
        raise HTTPException(status_code=503, detail="database unavailable")
    return {"status": "ready"}


@app.post("/search", response_model=SearchResponse)
async def search(request: SearchRequest) -> SearchResponse:
    vector = await embedder.embed(request.query)
    if len(vector) != settings.embedding_dimension:
        raise HTTPException(
            status_code=500,
            detail=f"Query embedding dim {len(vector)} != EMBEDDING_DIMENSION {settings.embedding_dimension}",
        )
    hits = searcher.search(request, vector)
    return SearchResponse(query=request.query, hits=hits)
