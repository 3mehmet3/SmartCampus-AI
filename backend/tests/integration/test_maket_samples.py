import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import delete, select, text

from app.api.v1.maket import get_bridge
from app.core.db import dispose_engine, session_factory
from app.main import app
from app.models import MaketSample
from app.services.maket import MaketBridge, sample_from, save_sample

SAMPLE = json.loads(
    (Path(__file__).resolve().parents[2] / "scripts" / "esp32_veri_sample.json").read_text(
        encoding="utf-8"
    )
)
T0 = datetime(2026, 12, 12, 13, 0, tzinfo=UTC)


async def test_sample_row_columns_and_raw(db_session):
    db_session.add(sample_from(T0, SAMPLE))
    await db_session.flush()

    row = (
        await db_session.execute(
            text(
                "SELECT fetched_at, mode, control, environment, running, sim_day, sim_minute,"
                " power_w, voltage_v, current_ma, raw FROM maket_samples WHERE fetched_at = :t"
            ),
            {"t": T0},
        )
    ).one()
    assert row[:10] == (T0, "auto", "YZ", "SIM", True, 2, 125, 4.95, 12.01, 412.5)
    assert row.raw == SAMPLE


async def test_save_sample_commits_one_row():
    at = datetime(2001, 1, 1, tzinfo=UTC)
    try:
        await save_sample(at, SAMPLE)
        async with session_factory()() as s:
            rows = (await s.scalars(select(MaketSample).where(MaketSample.fetched_at == at))).all()
        assert len(rows) == 1
        assert rows[0].raw == SAMPLE
    finally:
        async with session_factory()() as s:
            await s.execute(delete(MaketSample).where(MaketSample.fetched_at == at))
            await s.commit()
        await dispose_engine()


async def test_maket_power_history_comes_from_table(client, session):
    await session.execute(delete(MaketSample))  # rows a local server committed; rolled back
    now = datetime.now(UTC)
    for seconds_ago, watts in [(2400, 9.0), (9, 4.0), (6, None), (6, 2.0), (3, 3.0)]:
        raw = {**SAMPLE, "W": watts}
        session.add(sample_from(now - timedelta(seconds=seconds_ago), raw))
    await session.flush()

    bridge = MaketBridge(
        "http://esp32.local", httpx.MockTransport(lambda r: httpx.Response(200, json=SAMPLE))
    )
    app.dependency_overrides[get_bridge] = lambda: bridge
    response = await client.get("/api/v1/maket")

    assert response.status_code == 200
    body = response.json()
    assert body["connected"] is True
    assert [w for _, w in body["power_history"]] == [4.0, 2.0, 3.0]
    assert datetime.fromisoformat(body["power_history"][0][0]) == now - timedelta(seconds=9)
    assert body["energy_wh"] == pytest.approx(round((4.0 * 3 + 2.0 * 3) / 3600, 4))
    assert body["rooms"][0]["room_code"] == "AMFI"


async def test_rows_the_maket_lost_come_from_stored_samples(client, session):
    await session.execute(delete(MaketSample))
    done = {"wh": 0.1556, "bosa": 1118, "karanlik": 0, "dk": 480, "tamam": True}
    empty = {"wh": 0.0, "bosa": 0, "karanlik": 0, "dk": 0, "tamam": False}
    manual = {**empty, "wh": 0.2207}
    older, newer = T0, T0 + timedelta(minutes=5)
    session.add(sample_from(older, {**SAMPLE, "kova": [manual, {**done, "wh": 0.2}] + [empty] * 4}))
    session.add(sample_from(newer, {**SAMPLE, "kova": [empty, done] + [empty] * 4}))
    await session.flush()

    rebooted = {**SAMPLE, "kova": [empty] * 6}
    bridge = MaketBridge(
        "http://esp32.local", httpx.MockTransport(lambda r: httpx.Response(200, json=rebooted))
    )
    app.dependency_overrides[get_bridge] = lambda: bridge
    rows = (await client.get("/api/v1/maket")).json()["experiments"]

    assert (rows[0]["school_day_wh"], rows[0]["stored_at"]) == (39.7, older.isoformat())
    assert (rows[1]["school_day_wh"], rows[1]["stored_at"]) == (28.0, newer.isoformat())
    assert [r["done"] for r in rows[2:]] == [False] * 4
    assert "stored_at" not in rows[2]
