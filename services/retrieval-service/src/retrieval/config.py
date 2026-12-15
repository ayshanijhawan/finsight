"""Retrieval service settings."""

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/finsight",
        validation_alias=AliasChoices("DATABASE_URL"),
    )
    service_port: int = Field(default=8002, validation_alias=AliasChoices("RETRIEVAL_PORT"))
    embedding_provider: str = Field(
        default="local",
        validation_alias=AliasChoices("EMBEDDING_PROVIDER"),
        description="local (bge-small), openai, or hash (tests/CI).",
    )
    embedding_model: str = Field(
        default="BAAI/bge-small-en-v1.5",
        validation_alias=AliasChoices("EMBEDDING_MODEL"),
    )
    embedding_dimension: int = Field(default=384, validation_alias=AliasChoices("EMBEDDING_DIMENSION"))
    openai_api_key: str = Field(default="", validation_alias=AliasChoices("OPENAI_API_KEY"))
    openai_embedding_model: str = Field(
        default="text-embedding-3-small",
        validation_alias=AliasChoices("OPENAI_EMBEDDING_MODEL"),
    )
    openai_base_url: str = Field(default="", validation_alias=AliasChoices("OPENAI_BASE_URL"))
    reranker_model: str = Field(
        default="BAAI/bge-reranker-base",
        validation_alias=AliasChoices("RERANKER_MODEL"),
        description="sentence-transformers cross-encoder. Set RERANKER_PROVIDER=overlap to skip the download.",
    )
    reranker_provider: str = Field(
        default="local",
        validation_alias=AliasChoices("RERANKER_PROVIDER"),
        description="local (bge-reranker via sentence-transformers) or overlap (lexical, for tests).",
    )
    rrf_k: int = Field(default=60, validation_alias=AliasChoices("RRF_K"))
    candidate_k: int = Field(default=30, validation_alias=AliasChoices("RETRIEVAL_CANDIDATE_K"))
    default_top_k: int = Field(default=5, validation_alias=AliasChoices("RETRIEVAL_TOP_K"))


settings = Settings()
