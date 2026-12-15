"""Command-line entrypoints.

``ingest backfill`` publishes seed events (the API process must be consuming).
``ingest worker`` runs a standalone consumer, useful when the API is scaled
separately from indexing.
"""

import asyncio

import typer

from .api import BackfillRequest, run_backfill
from .config import settings
from .db import Database
from .embeddings import get_embedding_provider
from .events import EventBus
from .worker import IndexingWorker

app = typer.Typer(help="FinSight SEC ingestion commands", no_args_is_help=True)


@app.command()
def backfill(
    tickers: str = typer.Option(settings.seed_tickers, help="Comma-separated tickers"),
    years: int = typer.Option(settings.seed_years, help="How many fiscal years back to fetch"),
    forms: str = typer.Option(settings.seed_forms, help="Comma-separated forms, e.g. 10-K,10-Q"),
    limit: int = typer.Option(settings.max_filings_per_company, help="Max filings per company"),
) -> None:
    """Publish filing.new and xbrl.refresh events for the seed set."""
    request = BackfillRequest(
        tickers=[t.strip() for t in tickers.split(",") if t.strip()],
        years=years,
        forms=[f.strip() for f in forms.split(",") if f.strip()],
        limit_per_company=limit,
    )
    # Ensure the topic exists before publishing, even if the API is not up yet.
    EventBus().ensure_topic()
    result = asyncio.run(run_backfill(request))
    typer.echo(
        f"Published {result.published_filings} filings and {result.published_xbrl} XBRL refreshes "
        f"for {', '.join(result.tickers)}"
    )


@app.command()
def worker() -> None:
    """Consume filing.new until interrupted."""
    database = Database(settings.database_url, settings.embedding_dimension)
    database.ensure_schema()
    bus = EventBus()
    bus.ensure_topic()
    indexer = IndexingWorker(database, get_embedding_provider())
    typer.echo(f"Consuming {settings.kafka_topic_filings} on {settings.kafka_bootstrap_servers}")
    bus.start_consumer(indexer.handle)
    try:
        bus.block()
    except KeyboardInterrupt:
        typer.echo("Stopping")
    finally:
        bus.stop()
        asyncio.run(indexer.aclose())
        database.close()


if __name__ == "__main__":
    app()
