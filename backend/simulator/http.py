import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from simulator.scenario import Reading, RoomModel, Scenario
from smartcore.types import Campus

INGEST_PATH = "/api/v1/ingest/readings"


@dataclass
class HttpRunResult:
    packets: int = 0
    accepted: int = 0
    duplicates: int = 0
    rejected: list[dict[str, Any]] = field(default_factory=list)
    device_states: dict[str, str] = field(default_factory=dict)


def readings_payload(
    campus: Campus, readings: Mapping[str, Reading], at: datetime
) -> dict[str, Any]:
    """§6.3 body for one step, the same JSON the ESP32 sends; mode 1 = smart."""
    measured_at = at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = []
    for room in campus.rooms:
        r = readings[room.code]
        values = {
            "motion": 1 if r.motion else 0,
            "light": r.lux,
            "temperature": r.temperature_c,
            "mode": 1,
        }
        rows += [
            {"sensor_code": s.code, "measured_at": measured_at, "value": values[s.sensor_type]}
            for s in room.sensors
            if s.sensor_type in values
        ]
    return {"source": "simulator", "readings": rows}


async def run_http(
    scenario: Scenario,
    seed: int,
    campus: Campus,
    client: httpx.AsyncClient,
    api_key: str,
    speed: float,
    say: Callable[[str], None] = print,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> HttpRunResult:
    """Send each step to the ingest endpoint and apply the desired_state it returns."""
    tz = ZoneInfo(campus.timezone)
    model = RoomModel(scenario, seed)
    states = {d.code: "off" for room in campus.rooms for d in room.devices}
    lights = {
        room.code: [d.code for d in room.devices if d.device_type == "light"]
        for room in campus.rooms
    }
    result = HttpRunResult(device_states=states)
    step = timedelta(seconds=scenario.step_s)
    t = scenario.start
    while t < scenario.end:
        readings = {
            code: model.read(code, t, light_on=any(states[c] == "on" for c in devices))
            for code, devices in lights.items()
        }
        response = await client.post(
            INGEST_PATH,
            json=readings_payload(campus, readings, t),
            headers={"X-Device-Key": api_key},
        )
        response.raise_for_status()
        body = response.json()
        result.packets += 1
        result.accepted += body["accepted"]
        result.duplicates += body["duplicates"]
        result.rejected += body["rejected"]
        for code, state in body.get("desired_state", {}).items():
            if states.get(code) != state:
                say(f"{t.astimezone(tz):%H:%M:%S} {code} {state}")
            states[code] = state
        t += step
        if speed > 0 and t < scenario.end:
            await sleep(scenario.step_s / speed)
    return result
