import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app.services.maket import MaketBridge, normalize

SAMPLE = json.loads(
    (Path(__file__).resolve().parents[2] / "scripts" / "esp32_veri_sample.json").read_text(
        encoding="utf-8"
    )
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
    ]
    assert data["experiments"][1]["wh"] == 396.3


def test_normalize_tolerates_missing_fields():
    data = normalize({"mod": "MANUEL"})
    assert data["mode"] == "manual"
    assert data["rooms"][0]["light_pct"] is None
    assert data["experiments"] == []


async def test_snapshot_without_url_is_not_connected():
    result = await MaketBridge("").snapshot()
    assert result == {"connected": False, "error": "ESP32_URL tanımlı değil"}


async def test_snapshot_reads_veri_and_integrates_power():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json=SAMPLE)

    clock = Clock()
    b = bridge(handler, clock)
    first = await b.snapshot()
    assert first["connected"] is True
    assert calls == ["http://esp32.local/veri"]
    assert first["energy_wh"] == 0

    clock.now += timedelta(seconds=0.5)
    assert await b.snapshot() is first
    assert len(calls) == 1

    clock.now += timedelta(seconds=3)
    second = await b.snapshot()
    assert len(calls) == 2
    assert second["energy_wh"] == pytest.approx(round(4.95 * 3.5 / 3600, 4))
    assert len(second["power_history"]) == 2


async def test_long_gap_adds_no_energy():
    clock = Clock()
    b = bridge(lambda request: httpx.Response(200, json=SAMPLE), clock)
    await b.snapshot()
    clock.now += timedelta(minutes=5)
    assert (await b.snapshot())["energy_wh"] == 0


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
