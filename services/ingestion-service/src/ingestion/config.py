"""Configuration for the ingestion service.

Environment variables are read from the process environment and an optional
``.env`` file. See the repository ``.env.example`` for the full list.
"""

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ingestion service settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    sec_user_agent: str = Field(
        default="FinSight Research contact@example.com",
        validation_alias=AliasChoices("SEC_USER_AGENT", "INGESTION_SEC_USER_AGENT"),
        description="Descriptive User-Agent required by SEC EDGAR. Include a contact email.",
    )
    sec_rate_limit_per_second: float = Field(
        default=8.0,
        validation_alias=AliasChoices("SEC_RATE_LIMIT_PER_SECOND", "INGESTION_SEC_RATE_LIMIT"),
        description="Max SEC EDGAR requests per second. SEC fair-access guidance is 10/s.",
    )

    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/finsight",
        validation_alias=AliasChoices("DATABASE_URL", "INGESTION_DATABASE_URL"),
    )

    kafka_bootstrap_servers: str = Field(
        default="localhost:9092",
        validation_alias=AliasChoices("KAFKA_BOOTSTRAP_SERVERS", "INGESTION_KAFKA_BOOTSTRAP_SERVERS"),
    )
    kafka_topic_filings: str = Field(
        default="filing.new",
        validation_alias=AliasChoices("KAFKA_TOPIC_FILINGS", "INGESTION_KAFKA_TOPIC"),
    )
    kafka_group_id: str = Field(
        default="ingestion-indexer",
        validation_alias=AliasChoices("KAFKA_GROUP_ID", "INGESTION_KAFKA_GROUP_ID"),
    )

    embedding_provider: str = Field(
        default="local",
        validation_alias=AliasChoices("EMBEDDING_PROVIDER", "INGESTION_EMBEDDING_PROVIDER"),
        description="local (bge-small), openai (text-embedding-3-small), or hash (tests only).",
    )
    embedding_model: str = Field(
        default="BAAI/bge-small-en-v1.5",
        validation_alias=AliasChoices("EMBEDDING_MODEL", "INGESTION_EMBEDDING_MODEL"),
    )
    embedding_dimension: int = Field(
        default=384,
        validation_alias=AliasChoices("EMBEDDING_DIMENSION", "INGESTION_EMBEDDING_DIMENSION"),
        description="384 for bge-small, 1536 for text-embedding-3-small. Must match the pgvector column.",
    )
    openai_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("OPENAI_API_KEY", "INGESTION_OPENAI_API_KEY"),
    )
    openai_embedding_model: str = Field(
        default="text-embedding-3-small",
        validation_alias=AliasChoices("OPENAI_EMBEDDING_MODEL", "INGESTION_OPENAI_EMBEDDING_MODEL"),
    )
    openai_base_url: str = Field(
        default="",
        validation_alias=AliasChoices("OPENAI_BASE_URL", "INGESTION_OPENAI_BASE_URL"),
        description="Optional OpenAI-compatible base URL (for example the LiteLLM proxy).",
    )

    chunk_size: int = Field(default=800, validation_alias=AliasChoices("CHUNK_SIZE", "INGESTION_CHUNK_SIZE"))
    chunk_overlap: int = Field(
        default=120,
        validation_alias=AliasChoices("CHUNK_OVERLAP", "INGESTION_CHUNK_OVERLAP"),
    )

    service_port: int = Field(default=8001, validation_alias=AliasChoices("INGESTION_PORT", "SERVICE_PORT"))
    backfill_on_start: bool = Field(
        default=False,
        validation_alias=AliasChoices("BACKFILL_ON_START", "INGESTION_BACKFILL_ON_START"),
    )
    seed_tickers: str = Field(
        default="AAPL,MSFT,JPM,WFC,BAC",
        validation_alias=AliasChoices("SEED_TICKERS", "INGESTION_SEED_TICKERS"),
    )
    seed_years: int = Field(default=2, validation_alias=AliasChoices("SEED_YEARS", "INGESTION_SEED_YEARS"))
    seed_forms: str = Field(
        default="10-K,10-Q",
        validation_alias=AliasChoices("SEED_FORMS", "INGESTION_SEED_FORMS"),
    )
    max_filings_per_company: int = Field(
        default=4,
        validation_alias=AliasChoices("MAX_FILINGS_PER_COMPANY", "INGESTION_MAX_FILINGS"),
        description="Cap filings indexed per company during backfill (last N of the requested forms).",
    )

    otel_exporter_otlp_endpoint: str = Field(
        default="",
        validation_alias=AliasChoices("OTEL_EXPORTER_OTLP_ENDPOINT"),
    )
    log_level: str = Field(default="INFO", validation_alias=AliasChoices("LOG_LEVEL"))


settings = Settings()
