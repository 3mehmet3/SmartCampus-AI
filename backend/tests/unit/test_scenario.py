import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from simulator.scenario import RoomModel, load_scenario
from smartcore.campus import in_lecture, load_campus
from smartcore.params import resolve_params

TZ = "Europe/Istanbul"
DEMO = Path(__file__).resolve().parents[2] / "simulator" / "scenarios" / "demo.json"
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


def test_demo_scenario_covers_corridor_still_students_and_sunny_lab():
    campus = load_campus()
    demo = load_scenario(DEMO, campus.timezone)
    rooms = {r.code: r for r in campus.rooms}
    rules = {r.code: r for r in campus.rules}
    model = RoomModel(demo, seed=42)

    # Corridor: short visits, empty for most of the day
    empty = sum(
        model.people("KORIDOR", demo.start + timedelta(minutes=m)) == 0
        for m in range(int((demo.end - demo.start).total_seconds() // 60))
    )
    assert empty > 0.9 * (demo.end - demo.start).total_seconds() / 60

    # Amfi: students sit still in a lecture longer than the lecture Tvac
    lecture_tvac = resolve_params(rules["R01"].params, "AMFI")["lecture_vacancy_timeout_min"]
    [visit] = demo.people["AMFI"]
    [(still_from, still_to)] = visit.still
    assert in_lecture(rooms["AMFI"].lectures, still_from, campus.timezone)
    assert still_to - still_from > timedelta(minutes=lecture_tvac)

    # Lab: afternoon daylight alone goes above R05's off threshold
    lux_off = resolve_params(rules["R05"].params, "LAB")["lux_off_above"]
    peak_at, peak = max(demo.daylight_lux["LAB"], key=lambda point: point[1])
    assert peak > lux_off
    assert peak_at.astimezone(ZoneInfo(TZ)).hour >= 12
    assert model.people("LAB", peak_at) > 0
