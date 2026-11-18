"""Application settings, read from environment variables (architecture.md §8.3)."""

import sys
from functools import lru_cache

from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    # Optional: the app must start without a key; LLM features arrive in Phase 6.
    openrouter_api_key: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as exc:
        missing = ", ".join(str(err["loc"][0]).upper() for err in exc.errors())
        sys.exit(
            f"Configuration error: missing or invalid environment variable(s): {missing}.\n"
            "Set DATABASE_URL, e.g. postgresql+asyncpg://smartcampus:smartcampus@localhost:5432/smartcampus"
        )
