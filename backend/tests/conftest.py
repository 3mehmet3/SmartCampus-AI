"""Forces DATABASE_URL (test database), INGEST_API_KEY and an empty ESP32_URL (no maket
polling) before anything reads settings.

Unit tests need no database; integration fixtures live in tests/integration/conftest.py.
"""

import os

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://smartcampus:smartcampus@localhost:5432/smartcampus_test",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["INGEST_API_KEY"] = "test-ingest-key"
os.environ["ESP32_URL"] = ""

from app.core.config import get_settings  # noqa: E402  (needs DATABASE_URL set first)

get_settings.cache_clear()
