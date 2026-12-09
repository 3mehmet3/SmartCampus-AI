"""Forces DATABASE_URL to the test database before anything reads settings.

Unit tests need no database; integration fixtures live in tests/integration/conftest.py.
"""

import os

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://smartcampus:smartcampus@localhost:5432/smartcampus_test",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from app.core.config import get_settings  # noqa: E402  (needs DATABASE_URL set first)

get_settings.cache_clear()
