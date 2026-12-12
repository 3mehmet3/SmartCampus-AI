"""Application settings, read from environment variables (architecture.md §8.3)."""

import sys
from functools import lru_cache

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from advisor.client import DEFAULT_MODEL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    ingest_api_key: SecretStr
    # Optional: the app must start without an LLM key.
    openrouter_api_key: SecretStr | None = None
    llm_model: str = DEFAULT_MODEL
    llm_fallback_models: str = ""
    llm_timeout_seconds: float = 30
    llm_daily_request_budget: int = 40
    # Optional: base URL of the maket's ESP32 (e.g. http://192.168.1.50); empty = not connected.
    esp32_url: str = ""
    # With ESP32_URL set, /veri is read and stored in maket_samples this often (V21).
    maket_poll_seconds: float = Field(3, gt=0)

    @field_validator("ingest_api_key")
    @classmethod
    def ingest_key_not_empty(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("must not be empty")
        return value

    @property
    def fallback_models(self) -> list[str]:
        return [m.strip() for m in self.llm_fallback_models.split(",") if m.strip()]


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as exc:
        missing = ", ".join(str(err["loc"][0]).upper() for err in exc.errors())
        sys.exit(
            f"Configuration error: missing or invalid environment variable(s): {missing}.\n"
            "Set DATABASE_URL, e.g. postgresql+asyncpg://smartcampus:smartcampus@localhost:5432/smartcampus,\n"
            "and INGEST_API_KEY (not empty), the shared key devices send in X-Device-Key."
        )
