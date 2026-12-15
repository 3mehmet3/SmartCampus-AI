import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app.services.maket import (
    SIM_HOUR_S,
    MaketBridge,
    MaketOffline,
    energy_wh,
    keep_finished,
    normalize,
    poll,
    sample_from,
    start_polling,
    stop_polling,
)

SAMPLE = json.loads(
    (Path(__file__).resolve().parents[2] / "scripts" / "esp32_veri_sample.json").read_text(
        encoding="utf-8"
    )
)
FIRMWARE = (
    Path(__file__).resolve().parents[3] / "firmware" / "Akilli_Bina_YZ" / "Akilli_Bina_YZ.ino"
)
T0 = datetime(2026, 12, 12, 13, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def bridge(handler, clock=None) -> MaketBridge:
    return MaketBridge("http://esp32.local/", httpx.MockTransport(handler), clock or Clock())


def test_normalize_maps_rooms_fans_and_experiments():
    data = normalize(SAMPLE)

    assert [r["room_code"] for r in data["rooms"]] == ["AMFI", "KORIDOR", "SINIF", "LAB"]
    amfi, koridor, _, lab = data["rooms"]
    assert (amfi["occupied"], amfi["light_pct"], amfi["fan_pct"]) == (True, 47, 59)
    assert (lab["fan_pct"], koridor["fan_pct"]) == (100, None)
    assert len(amfi["learned"]) == len(data["model_hours"]) == 8
    assert data["mode"] == "auto"
    assert data["power"] == {"ma": 412.5, "v": 12.01, "w": 4.95}
    assert data["sensors"]["light_raw"] == 612
    labels = [e["label"] for e in data["experiments"]]
    assert labels == [
        "Manuel",
        "Klasik",
        "Kural tabanlı",
        "YZ (öğrenmeden)",
        "YZ (öğrendikten sonra)",
        "Backend (kural motoru)",
    ]
    assert data["experiments"][1]["wh"] == 396.3
    assert data["experiments"][1]["school_day_wh"] == 71334.0
    assert data["backend_link"] == {
        "ok": True,
        "status_code": 202,
        "requests": 1105,
        "errors": 0,
        "url": "http://172.20.10.4:8000",
    }


def test_school_day_energy_accounts_for_the_slower_backend_day():
    kova = [{"wh": 0.1556}] * 5 + [{"wh": 0.1651}]
    rows = normalize({"kova": kova})["experiments"]
    assert [r["school_day_wh"] for r in rows] == [28.0, 28.0, 28.0, 28.0, 28.0, 14.9]
    assert normalize({"kova": [{}]})["experiments"][0]["school_day_wh"] is None


def test_lost_rows_show_their_stored_result():
    done = {"wh": 0.1556, "bosa": 1118, "karanlik": 0, "dk": 480, "tamam": True}
    empty = {"wh": 0.0, "bosa": 0, "karanlik": 0, "dk": 0, "tamam": False}
    running = {"wh": 0.01, "bosa": 3, "karanlik": 0, "dk": 40, "tamam": False}
    live = normalize({"kova": [empty, empty, running]})["experiments"]
    stored = {1: (T0, done), 2: (T0, done)}

    manual, klasik, kural = keep_finished(live, stored)

    assert manual == live[0]
    assert (klasik["school_day_wh"], klasik["done"]) == (28.0, True)
    assert klasik["stored_at"] == T0.isoformat()
    assert kural == live[2]


def test_sim_hours_match_firmware():
    source = FIRMWARE.read_text(encoding="utf-8")
    normal = float(re.search(r"const float SIM_SAAT_SN = ([0-9.]+)", source).group(1))
    backend = float(re.search(r"const float BACKEND_SIM_SAAT_SN = ([0-9.]+)", source).group(1))
    assert SIM_HOUR_S == (normal,) * 5 + (backend,)


def test_normalize_tolerates_missing_fields():
    data = normalize({"mod": "MANUEL"})
    assert data["mode"] == "manual"
    assert data["rooms"][0]["light_pct"] is None
    assert data["experiments"] == []
    assert data["backend_link"]["ok"] is None


async def test_snapshot_without_url_is_not_connected():
    result = await MaketBridge("").snapshot()
    assert result == {"connected": False, "error": "ESP32_URL tanımlı değil"}


async def test_snapshot_reads_veri_and_keeps_raw_answer():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json=SAMPLE)

    clock = Clock()
    b = bridge(handler, clock)
    first = await b.snapshot()
    assert first["connected"] is True
    assert first["fetched_at"] == T0.isoformat()
    assert calls == ["http://esp32.local/veri"]
    assert b.last_reading == (T0, SAMPLE)

    clock.now += timedelta(seconds=0.5)
    assert await b.snapshot() is first
    assert len(calls) == 1

    clock.now += timedelta(seconds=3)
    await b.snapshot()
    assert len(calls) == 2
    assert b.last_reading[0] == clock.now


def test_energy_integrates_power_and_skips_long_gaps():
    points = [
        (T0, 4.0),
        (T0 + timedelta(seconds=3), 2.0),
        (T0 + timedelta(minutes=5), 2.0),
        (T0 + timedelta(minutes=5, seconds=6), 1.0),
    ]
    assert energy_wh(points) == pytest.approx((4.0 * 3 + 2.0 * 6) / 3600)
    assert energy_wh(points, max_gap_s=300) == pytest.approx((4.0 * 3 + 2.0 * 297 + 12) / 3600)
    assert energy_wh(points[:1]) == energy_wh([]) == 0


def test_sample_from_maps_columns_and_keeps_raw():
    row = sample_from(T0, SAMPLE)
    assert (row.fetched_at, row.mode, row.control, row.environment, row.running) == (
        T0,
        "auto",
        "YZ",
        "SIM",
        True,
    )
    assert (row.sim_day, row.sim_minute) == (2, 125)
    assert (row.power_w, row.voltage_v, row.current_ma) == (4.95, 12.01, 412.5)
    assert row.raw is SAMPLE


def test_sample_from_unexpected_types_become_null():
    raw = {"gun": "2", "dk": 12.5, "W": True, "V": None, "mA": "x", "kontrol": 3}
    row = sample_from(T0, raw)
    assert (row.sim_day, row.sim_minute, row.power_w, row.voltage_v, row.current_ma) == (None,) * 5
    assert row.control == "3"
    assert row.running is False
    assert row.raw is raw


class FakeBridge:
    url = "http://esp32.local"

    def __init__(self, states):
        self.states = iter(states)
        self.last_reading = None

    async def snapshot(self):
        state = next(self.states)
        if isinstance(state, Exception):
            raise state
        if state is None:
            return {"connected": False, "error": "ConnectError"}
        if state == "same":
            return {"connected": True}
        self.last_reading = (T0, {"n": state})
        return {"connected": True}


class Stop(Exception):
    pass


def stop_after(turns):
    count = 0

    async def sleep(seconds):
        nonlocal count
        assert seconds == 3
        count += 1
        if count == turns:
            raise Stop

    return sleep


async def run_poll(states, write):
    with pytest.raises(Stop):
        await poll(FakeBridge(states), write, 3, sleep=stop_after(len(states)))


async def test_poll_writes_only_new_connected_readings():
    written = []

    async def write(at, raw):
        written.append(raw["n"])

    await run_poll([1, "same", None, 2, None], write)
    assert written == [1, 2]


async def test_poll_logs_connection_changes_only(caplog):
    async def write(at, raw):
        pass

    await run_poll([None, None, None, 1, 2, None, None], write)
    messages = [r.getMessage() for r in caplog.records]
    assert len(messages) == 3
    assert "not connected" in messages[0] and "not connected" in messages[2]


async def test_poll_survives_errors():
    written = []

    async def write(at, raw):
        if raw["n"] == 1:
            raise OSError("database down")
        written.append(raw["n"])

    await run_poll([RuntimeError("boom"), 1, 2, 3], write)
    assert written == [2, 3]


async def test_poll_stops_when_cancelled():
    async def write(at, raw):
        pass

    b = FakeBridge(iter(lambda: None, 0))
    task = start_polling(b, 0.01, write)
    await asyncio.sleep(0.05)
    await stop_polling(task)
    assert task.cancelled()


async def test_no_polling_without_url():
    assert start_polling(MaketBridge(""), 3) is None
    await stop_polling(None)


@pytest.mark.parametrize(
    "response",
    [httpx.Response(500), httpx.Response(200, text="not json")],
)
async def test_bad_esp32_answer_is_not_connected(response):
    result = await bridge(lambda request: response).snapshot()
    assert result["connected"] is False


async def test_unreachable_esp32_is_not_connected():
    def handler(request):
        raise httpx.ConnectError("no route", request=request)

    result = await bridge(handler).snapshot()
    assert result == {"connected": False, "error": "ConnectError"}


async def test_maket_endpoint_reports_not_connected_without_url():
    from app.api.v1.maket import get_bridge
    from app.main import app

    get_bridge.cache_clear()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/maket")
    get_bridge.cache_clear()
    assert response.status_code == 200
    assert response.json() == {"connected": False, "error": "ESP32_URL tanımlı değil"}


async def test_command_goes_to_komut_and_refreshes_the_next_snapshot():
    calls = []

    def handler(request):
        calls.append((request.url.path, request.url.params.get("c")))
        return (
            httpx.Response(200, json=SAMPLE) if request.url.path == "/veri" else httpx.Response(200)
        )

    b = bridge(handler)
    await b.snapshot()
    await b.command("baslat")
    await b.snapshot()

    assert calls == [("/veri", None), ("/komut", "baslat"), ("/veri", None)]


async def test_command_rejects_unknown_names_and_reports_an_unreachable_maket():
    def down(request):
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(ValueError):
        await bridge(down).command("reboot")
    with pytest.raises(MaketOffline):
        await bridge(down).command("yz")
    with pytest.raises(MaketOffline):
        await MaketBridge("").command("yz")
