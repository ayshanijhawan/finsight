"""Redpanda / Kafka publisher and consumer for ``filing.new`` events.

Indexing is event-driven: the API (or CLI) publishes a filing reference, and
the consumer fetches, parses, embeds, and upserts it. Payloads carry metadata
only — the document bytes stay on EDGAR and are re-fetched by the worker.
"""

import json
import threading
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

import structlog

from .config import settings
from .models import FilingMetadata

logger = structlog.get_logger()


def _json_default(value: Any) -> str:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    raise TypeError(f"Not serializable: {type(value)!r}")


class EventBus:
    """Kafka producer/consumer. Connection errors surface to the caller."""

    def __init__(
        self,
        bootstrap_servers: str | None = None,
        topic: str | None = None,
        group_id: str | None = None,
    ):
        self.bootstrap_servers = bootstrap_servers or settings.kafka_bootstrap_servers
        self.topic = topic or settings.kafka_topic_filings
        self.group_id = group_id or settings.kafka_group_id
        self._producer = None
        self._consumer_thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.started = False

    def _kafka(self):
        from kafka import KafkaProducer
        from kafka.admin import KafkaAdminClient, NewTopic
        from kafka.errors import TopicAlreadyExistsError

        return KafkaProducer, KafkaAdminClient, NewTopic, TopicAlreadyExistsError

    def ensure_topic(self) -> None:
        _, KafkaAdminClient, NewTopic, TopicAlreadyExistsError = self._kafka()
        admin = KafkaAdminClient(
            bootstrap_servers=self.bootstrap_servers,
            client_id="ingestion-admin",
            request_timeout_ms=10000,
        )
        try:
            admin.create_topics([NewTopic(name=self.topic, num_partitions=3, replication_factor=1)])
            logger.info("Created topic", topic=self.topic)
        except TopicAlreadyExistsError:
            logger.info("Topic exists", topic=self.topic)
        finally:
            admin.close()

    def _get_producer(self):
        if self._producer is None:
            KafkaProducer, _, _, _ = self._kafka()
            self._producer = KafkaProducer(
                bootstrap_servers=self.bootstrap_servers,
                value_serializer=lambda v: json.dumps(v, default=_json_default).encode(),
                linger_ms=20,
                retries=5,
            )
        return self._producer

    def publish_filing(self, filing: FilingMetadata) -> None:
        """Publish a ``filing.new`` event. The consumer does the indexing."""
        payload = {
            "event_type": "filing.new",
            "timestamp": datetime.utcnow().isoformat(),
            "filing": filing.model_dump(mode="json"),
        }
        self._get_producer().send(self.topic, payload).get(timeout=30)
        logger.info(
            "Published filing.new",
            ticker=filing.ticker,
            form=filing.form_type.value,
            accession=filing.accession_number,
        )

    def publish_xbrl(self, ticker: str, cik: str) -> None:
        payload = {
            "event_type": "xbrl.refresh",
            "timestamp": datetime.utcnow().isoformat(),
            "ticker": ticker,
            "cik": cik,
        }
        self._get_producer().send(self.topic, payload).get(timeout=30)
        logger.info("Published xbrl.refresh", ticker=ticker)

    def flush(self) -> None:
        if self._producer is not None:
            self._producer.flush()

    def start_consumer(self, handler: Callable[[dict], None]) -> None:
        """Run the consumer loop on a background thread."""
        if self._consumer_thread and self._consumer_thread.is_alive():
            return

        def _loop() -> None:
            from kafka import KafkaConsumer

            consumer = KafkaConsumer(
                self.topic,
                bootstrap_servers=self.bootstrap_servers,
                group_id=self.group_id,
                auto_offset_reset="earliest",
                enable_auto_commit=False,
                value_deserializer=lambda raw: json.loads(raw.decode()),
                consumer_timeout_ms=1000,
            )
            self.started = True
            logger.info("Filing consumer started", topic=self.topic, group=self.group_id)
            try:
                while not self._stop.is_set():
                    records = consumer.poll(timeout_ms=1000)
                    for batch in records.values():
                        for record in batch:
                            try:
                                handler(record.value)
                                consumer.commit()
                            except Exception as exc:
                                logger.exception("Failed to handle event", error=str(exc))
            finally:
                consumer.close()
                self.started = False

        self._stop.clear()
        self._consumer_thread = threading.Thread(target=_loop, name="filing-consumer", daemon=True)
        self._consumer_thread.start()

    def block(self) -> None:
        """Block the caller until ``stop`` is requested."""
        while not self._stop.wait(timeout=1.0):
            continue

    def stop(self) -> None:
        self._stop.set()
        if self._consumer_thread:
            self._consumer_thread.join(timeout=5)
        if self._producer is not None:
            self._producer.close()
            self._producer = None
