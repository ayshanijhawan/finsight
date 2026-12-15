"""Event handler shared by the API process and the CLI worker."""

import structlog

from .embeddings import EmbeddingProvider
from .models import FilingMetadata, FormType
from .pipeline import index_filing, index_xbrl, run_async
from .sec_client import SECClient

logger = structlog.get_logger()


class IndexingWorker:
    """Turns ``filing.new`` and ``xbrl.refresh`` events into database rows."""

    def __init__(self, db, embedder: EmbeddingProvider, sec: SECClient | None = None):
        self.db = db
        self.embedder = embedder
        self.sec = sec or SECClient()

    def handle(self, event: dict) -> None:
        event_type = event.get("event_type")
        if event_type == "filing.new":
            filing = FilingMetadata.model_validate(event["filing"])
            # model_validate may leave form_type as a string if the enum value was dumped.
            if not isinstance(filing.form_type, FormType):
                filing.form_type = FormType(filing.form_type)
            run_async(index_filing(filing, self.sec, self.db, self.embedder))
            return
        if event_type == "xbrl.refresh":
            run_async(index_xbrl(event["ticker"], self.sec, self.db))
            return
        logger.warning("Ignoring unknown event", event_type=event_type)

    async def aclose(self) -> None:
        await self.sec.close()
