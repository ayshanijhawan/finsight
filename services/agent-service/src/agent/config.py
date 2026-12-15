"""Agent service settings."""

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/finsight",
        validation_alias=AliasChoices("DATABASE_URL"),
    )
    retrieval_url: str = Field(
        default="http://localhost:8002",
        validation_alias=AliasChoices("RETRIEVAL_URL"),
    )
    litellm_base_url: str = Field(
        default="http://localhost:4000/v1",
        validation_alias=AliasChoices("LITELLM_BASE_URL"),
    )
    litellm_api_key: str = Field(
        default="sk-finsight-dev",
        validation_alias=AliasChoices("LITELLM_MASTER_KEY", "LITELLM_API_KEY"),
    )
    cheap_model: str = Field(default="cheap", validation_alias=AliasChoices("CHEAP_MODEL"))
    strong_model: str = Field(default="strong", validation_alias=AliasChoices("STRONG_MODEL"))
    planner_mode: str = Field(
        default="llm",
        validation_alias=AliasChoices("PLANNER_MODE"),
        description="llm calls the cheap model, then falls back to the heuristic planner. heuristic skips the LLM.",
    )
    answer_mode: str = Field(
        default="llm",
        validation_alias=AliasChoices("ANSWER_MODE"),
        description="llm uses the strong model. deterministic formats tool output with no model call.",
    )
    service_port: int = Field(default=8003, validation_alias=AliasChoices("AGENT_PORT"))
    mcp_port: int = Field(default=8004, validation_alias=AliasChoices("MCP_PORT"))
    request_timeout_seconds: float = Field(default=120.0, validation_alias=AliasChoices("AGENT_TIMEOUT_SECONDS"))


settings = Settings()
