"""POST /api/v1/ingest/readings against real PostgreSQL, rolled back after each test."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.db import get_session
from app.main import app
from app.models import AutomationDecision, Device, SensorReading
from scripts.seed import seed
from smartcore.engine import ENGINE_VERSION
from tests.conftest import TEST_DATABASE_URL

KEY = {"X-Device-Key": "test-ingest-key"}
# Thursday 2026-12-17 10:00 Istanbul: no lecture anywhere
T0 = datetime(2026, 12, 17, 7, 0, tzinfo=UTC)


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    """One outer transaction; the API's commits become savepoints and everything rolls back."""
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.connect() as conn:
        await conn.begin()
        s = AsyncSession(bind=conn, join_transaction_mode="create_savepoint")
        await seed(s)
        yield s
        await s.close()
        await conn.rollback()
    await engine.dispose()


@pytest.fixture
async def client(session) -> AsyncIterator[httpx.AsyncClient]:
    async def override() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = override
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


def packet(at: datetime, room: str = "AMFI", motion: int = 1, lux: float = 120, mode: int = 1):
    stamp = at.strftime("%Y-%m-%dT%H:%M:%SZ")
    values = {"PIR": motion, "LUX": lux, "TEMP": 22.0, "MODE": mode}
    return {
        "source": "simulator",
        "readings": [
            {"sensor_code": f"{room}-{kind}-1", "measured_at": stamp, "value": value}
            for kind, value in values.items()
        ],
    }


async def post(client, body, headers=KEY):
    return await client.post("/api/v1/ingest/readings", json=body, headers=headers)


async def test_requires_device_key(client, session):
    assert (await post(client, packet(T0), headers={})).status_code == 401
    assert (await post(client, packet(T0), headers={"X-Device-Key": "wrong"})).status_code == 401
    assert await session.scalar(select(SensorReading.id).limit(1)) is None


async def test_response_contains_desired_state(client):
    response = await post(client, packet(T0))
    assert response.status_code == 202
    body = response.json()
    assert (body["accepted"], body["duplicates"], body["rejected"]) == (4, 0, [])
    assert body["desired_state"] == {"AMFI-FAN-1": "off", "AMFI-LED-1": "on"}


async def test_duplicate_reading_ignored(client, session):
    await post(client, packet(T0))
    body = (await post(client, packet(T0))).json()
    assert (body["accepted"], body["duplicates"]) == (0, 4)
    count = len(list(await session.scalars(select(SensorReading.id))))
    assert count == 4


async def test_unknown_sensor_rejects_only_that_row(client):
    body = packet(T0)
    unknown = {**body["readings"][0], "sensor_code": "B201-PIR-9"}
    body["readings"].insert(1, unknown)
    result = (await post(client, body)).json()
    assert result["accepted"] == 4
    assert result["rejected"] == [
        {"index": 1, "sensor_code": "B201-PIR-9", "reason": "unknown_sensor"}
    ]
    assert result["desired_state"]["AMFI-LED-1"] == "on"


async def test_vacant_after_tvac_turns_light_off(client, session):
    assert (await post(client, packet(T0))).json()["desired_state"]["AMFI-LED-1"] == "on"
    later = T0 + timedelta(minutes=10, seconds=10)
    body = (await post(client, packet(later, motion=0, lux=420))).json()
    assert body["desired_state"]["AMFI-LED-1"] == "off"
    last = await session.scalar(
        select(AutomationDecision).order_by(AutomationDecision.id.desc()).limit(1)
    )
    assert (last.action, last.reason_code, last.inputs["occupancy_state"]) == (
        "turn_off",
        "R01",
        "vacant",
    )


async def test_manual_mode_makes_no_decision(client, session):
    body = (await post(client, packet(T0, mode=0))).json()
    assert body["desired_state"] == {"AMFI-FAN-1": "off", "AMFI-LED-1": "off"}
    assert await session.scalar(select(AutomationDecision.id).limit(1)) is None


async def test_decision_row_has_inputs_params_engine_version(client, session):
    await post(client, packet(T0))
    row = await session.scalar(select(AutomationDecision))
    led = await session.scalar(select(Device).where(Device.code == "AMFI-LED-1"))
    assert (row.device_id, row.action, row.rule_id is not None) == (led.id, "turn_on", True)
    assert row.engine_version == ENGINE_VERSION
    assert row.rule_params == {"lux_on_below": 300, "lux_off_above": 500}
    assert row.inputs["lux"] == 120
    assert row.inputs["occupancy_state"] == "occupied"
    assert row.evaluated_at == T0
