import json
from datetime import UTC, datetime, timedelta

import pytest

from simulator.scenario import RoomModel, load_scenario

TZ = "Europe/Istanbul"
SCENARIO = {
    "name": "mini",
    "date": "2026-12-16",
    "start": "09:00",
    "end": "10:00",
    "step_s": 10,
    "people": {
        "AMFI": [{"enter": "09:05", "leave": "09:50", "count": 30, "still": [["09:20", "09:30"]]}]
    },
    "daylight_lux": {"LAB": [["09:00", 100], ["10:00", 700]]},
    "temperature_c": {"AMFI": [["09:00", 21.0], ["10:00", 27.0]]},
    "motion_prob_per_step": 0.35,
    "lamp_lux": 150,
}


@pytest.fixture
def scenario(tmp_path):
    path = tmp_path / "mini.json"
    path.write_text(json.dumps(SCENARIO), encoding="utf-8")
    return load_scenario(path, TZ)


def utc(hour: int, minute: int) -> datetime:
    return datetime(2026, 12, 16, hour - 3, minute, tzinfo=UTC)


def trace(model: RoomModel, room: str) -> list:
    at, end, out = model.scenario.start, model.scenario.end, []
    while at < end:
        out.append(model.read(room, at, light_on=False))
        at += timedelta(seconds=model.scenario.step_s)
    return out


def test_scenario_times_are_istanbul_wall_clock_in_utc(scenario):
    assert scenario.start == utc(9, 0)
    assert scenario.end == utc(10, 0)
    [visit] = scenario.people["AMFI"]
    assert (visit.enter, visit.leave) == (utc(9, 5), utc(9, 50))
    assert visit.still == ((utc(9, 20), utc(9, 30)),)


def test_people_follow_enter_and_leave(scenario):
    model = RoomModel(scenario, seed=1)
    assert model.people("AMFI", utc(9, 4)) == 0
    assert model.people("AMFI", utc(9, 5)) == 30
    assert model.people("AMFI", utc(9, 49)) == 30
    assert model.people("AMFI", utc(9, 50)) == 0
    assert model.people("KORIDOR", utc(9, 30)) == 0


def test_still_or_absent_people_make_no_motion(scenario):
    model = RoomModel(scenario, seed=1)
    steps = trace(model, "AMFI")
    still = [r.motion for i, r in enumerate(steps) if 20 * 6 <= i < 30 * 6]
    absent = [r.motion for i, r in enumerate(steps) if i < 5 * 6 or i >= 50 * 6]
    present = [r.motion for i, r in enumerate(steps) if 5 * 6 <= i < 20 * 6]
    assert not any(still)
    assert not any(absent)
    assert any(present)


def test_room_model_same_seed_same_readings(scenario):
    assert trace(RoomModel(scenario, seed=7), "AMFI") == trace(RoomModel(scenario, seed=7), "AMFI")
    assert trace(RoomModel(scenario, seed=7), "AMFI") != trace(RoomModel(scenario, seed=8), "AMFI")


def test_daylight_and_lamp_make_lux(scenario):
    model = RoomModel(scenario, seed=3)
    dark = model.read("LAB", utc(9, 0), light_on=False).lux
    lit = model.read("LAB", utc(9, 0), light_on=True).lux
    noon = model.read("LAB", utc(9, 30), light_on=False).lux
    assert 60 <= dark <= 140
    assert 210 <= lit <= 290
    assert 360 <= noon <= 440
    temperature = model.read("AMFI", utc(9, 30), light_on=False).temperature_c
    assert temperature == pytest.approx(24, abs=0.5)
