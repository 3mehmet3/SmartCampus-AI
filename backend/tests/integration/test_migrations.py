"""alembic upgrade head, downgrade -1 and downgrade base all work on the test database."""

import asyncio

import asyncpg
from alembic import command

from tests.conftest import TEST_DATABASE_URL
from tests.integration.conftest import alembic_config

EXPECTED_TABLES = {
    "classrooms",
    "devices",
    "sensors",
    "sensor_readings",
    "schedules",
    "occupancy_periods",
    "manual_overrides",
    "automation_rules",
    "automation_decisions",
    "device_state_history",
    "energy_consumption",
    "llm_interactions",
    "rule_changes",
    "maket_samples",
}


async def _fetch_tables() -> set[str]:
    conn = await asyncpg.connect(TEST_DATABASE_URL.replace("+asyncpg", ""))
    try:
        rows = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        return {row["tablename"] for row in rows}
    finally:
        await conn.close()


def _tables() -> set[str]:
    return asyncio.run(_fetch_tables())


def test_downgrade_base_and_upgrade_head():
    cfg = alembic_config()

    command.downgrade(cfg, "base")
    assert _tables() & EXPECTED_TABLES == set()

    command.upgrade(cfg, "head")
    assert EXPECTED_TABLES <= _tables()


def test_downgrade_one_drops_maket_samples_only():
    cfg = alembic_config()

    command.downgrade(cfg, "-1")
    tables = _tables()
    assert "maket_samples" not in tables
    assert EXPECTED_TABLES - {"maket_samples"} <= tables

    command.upgrade(cfg, "head")
    assert EXPECTED_TABLES <= _tables()
