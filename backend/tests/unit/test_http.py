import json
from pathlib import Path

import httpx
import pytest

from simulator.__main__ import main
from simulator.http import INGEST_PATH, run_http
from simulator.scenario import load_scenario
from smartcore.campus import load_campus

MINI = {
    "name": "mini",
    "date": "2026-12-16",
    "start": "09:00",
    "end": "09:01",
    "step_s": 20,
    "people": {"AMFI": [{"enter": "09:00", "leave": "09:01", "count": 30}]},
    "daylight_lux": {"AMFI": [["09:00", 100], ["09:01", 100]]},
    "temperature_c": {"AMFI": [["09:00", 24.0], ["09:01", 24.0]]},
    "motion_prob_per_step": 1.0,
}


class FakeIngest:
    """Answers like §2.5: AMFI light on after the first packet, one unknown row rejected."""

    def __init__(self, status: int = 202) -> None:
        self.status = status
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        body = {
            "accepted": len(json.loads(request.content)["readings"]) - 1,
            "duplicates": 0,
            "rejected": [{"index": 0, "sensor_code": "AMFI-PIR-1", "reason": "unknown_sensor"}],
            "desired_state": {"AMFI-LED-1": "on", "AMFI-FAN-1": "off"},
        }
        return httpx.Response(self.status, json=body)


@pytest.fixture
def scenario(tmp_path: Path):
    path = tmp_path / "mini.json"
    path.write_text(json.dumps(MINI), encoding="utf-8")
    return load_scenario(path, "Europe/Istanbul")


async def test_sends_esp32_json_and_applies_desired_state(scenario):
    campus = load_campus()
    fake, said, slept = FakeIngest(), [], []

    async def sleep(s: float) -> None:
        slept.append(s)

    transport = httpx.MockTransport(fake)
    async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
        result = await run_http(scenario, 42, campus, client, "k-test", 10, said.append, sleep)

    assert result.packets == len(fake.requests) == 3
    assert slept == [2.0, 2.0]
    assert said == ["09:00:00 AMFI-LED-1 on"]
    assert result.device_states["AMFI-LED-1"] == "on"
    assert len(result.rejected) == 3

    first, second = (json.loads(r.content) for r in fake.requests[:2])
    request = fake.requests[0]
    assert request.url.path == INGEST_PATH
    assert request.headers["X-Device-Key"] == "k-test"
    assert first["source"] == "simulator"
    sensors = [s.code for room in campus.rooms for s in room.sensors]
    assert [r["sensor_code"] for r in first["readings"]] == sensors
    rows = {r["sensor_code"]: r for r in first["readings"]}
    assert rows["AMFI-PIR-1"]["measured_at"] == "2026-12-16T06:00:00Z"
    assert rows["AMFI-PIR-1"]["value"] == 1
    assert rows["AMFI-MODE-1"]["value"] == 1
    assert rows["SINIF-PIR-1"]["value"] == 0
    lux = {r["sensor_code"]: r["value"] for r in second["readings"]}["AMFI-LUX-1"]
    assert lux > rows["AMFI-LUX-1"]["value"] + 100


async def test_error_status_raises(scenario):
    transport = httpx.MockTransport(FakeIngest(status=401))
    async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
        with pytest.raises(httpx.HTTPStatusError):
            await run_http(scenario, 42, load_campus(), client, "wrong", 0)


def test_cli_http_needs_ingest_key(monkeypatch, capsys):
    monkeypatch.delenv("INGEST_API_KEY", raising=False)
    assert main(["http"]) == 2
    assert "INGEST_API_KEY" in capsys.readouterr().err
