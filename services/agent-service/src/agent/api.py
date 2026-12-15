"""Chat API with server-sent events."""

import json
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import Depends, FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .service import ResearchAgent
from .telemetry import setup_telemetry

logger = structlog.get_logger()


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    tickers: list[str] | None = None
    fiscal_years: list[int] | None = None


def _filters(request: ChatRequest) -> dict[str, Any]:
    filters: dict[str, Any] = {}
    if request.tickers:
        filters["tickers"] = request.tickers
    if request.fiscal_years:
        filters["fiscal_years"] = request.fiscal_years
    return filters


def get_agent() -> ResearchAgent:
    return app.state.agent


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_telemetry("agent-service")
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        FastAPIInstrumentor.instrument_app(app)
        HTTPXClientInstrumentor().instrument()
    except Exception as exc:
        logger.info("OpenTelemetry instrumentation skipped", error=str(exc))
    app.state.agent = ResearchAgent()
    yield
    app.state.agent.tools.facts.close()


app = FastAPI(title="FinSight Agent", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "agent"}


@app.post("/chat")
async def chat(request: ChatRequest, agent: ResearchAgent = Depends(get_agent)) -> dict:
    return await agent.answer(request.message, _filters(request))


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest, agent: ResearchAgent = Depends(get_agent)) -> StreamingResponse:
    async def events():
        async for item in agent.stream(request.message, _filters(request)):
            payload = json.dumps(item["data"], default=str)
            yield f"event: {item['event']}\ndata: {payload}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
