from dataclasses import replace
from datetime import UTC, datetime, timedelta

from smartcore.campus import load_campus
from smartcore.engine import evaluate
from smartcore.types import DeviceSnapshot, OccupancyStatus, RoomSnapshot

NOW = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)
RULES = load_campus().rules


def room(
    state="occupied",
    light="off",
    fan="off",
    lux=None,
    temp=None,
    in_lecture=True,
    motion_min_ago=1.0,
    room_code="AMFI",
    **device_kw,
) -> RoomSnapshot:
    return RoomSnapshot(
        room_code=room_code,
        now=NOW,
        mode="smart",
        in_lecture=in_lecture,
        occupancy=OccupancyStatus(
            state=state,
            since=NOW - timedelta(minutes=30),
            last_motion_at=NOW - timedelta(minutes=motion_min_ago),
            last_sample_at=NOW,
        ),
        lux=lux,
        temperature_c=temp,
        devices=(
            DeviceSnapshot(
                f"{room_code}-LED-1", "light", light, None, device_kw.get("led_override")
            ),
            DeviceSnapshot(
                f"{room_code}-FAN-1",
                "fan",
                fan,
                device_kw.get("fan_changed_at"),
                device_kw.get("fan_override"),
            ),
        ),
    )


def actions(decisions):
    return {(d.device_code.split("-")[1], d.action, d.rule_code) for d in decisions}


def test_manual_mode_returns_no_decisions():
    snap = replace(room(state="vacant", light="on", fan="on"), mode="manual")
    assert evaluate(snap, RULES) == []


def test_r01_vacant_light_off():
    assert actions(evaluate(room(state="vacant", light="on"), RULES)) == {
        ("LED", "turn_off", "R01")
    }


def test_r05_on_below_off_above():
    assert actions(evaluate(room(lux=299), RULES)) == {("LED", "turn_on", "R05")}
    assert actions(evaluate(room(light="on", lux=501), RULES)) == {("LED", "turn_off", "R05")}


def test_r05_no_toggle_between_thresholds():
    assert evaluate(room(light="off", lux=400), RULES) == []
    assert evaluate(room(light="on", lux=400), RULES) == []
    assert evaluate(room(light="on", lux=299), RULES) == []


def test_r06_fan_hysteresis():
    assert actions(evaluate(room(temp=26.5), RULES)) == {("FAN", "turn_on", "R06")}
    assert evaluate(room(fan="on", temp=24.0), RULES) == []
    assert evaluate(room(fan="off", temp=24.0), RULES) == []
    assert actions(evaluate(room(fan="on", temp=22.9), RULES)) == {("FAN", "turn_off", "R06")}


def test_r06_vacant_turns_fan_off():
    # V13: temperature is not needed to switch a vacant room's fan off
    assert actions(evaluate(room(state="vacant", fan="on", temp=None), RULES)) == {
        ("FAN", "turn_off", "R06")
    }


def test_unknown_in_lecture_keeps_devices():
    snap = room(state="unknown", light="on", fan="on", lux=900, temp=15, motion_min_ago=60)
    assert evaluate(snap, RULES) == []


def test_r07_after_hours_all_off():
    snap = room(state="unknown", light="on", fan="on", in_lecture=False, motion_min_ago=5)
    assert actions(evaluate(snap, RULES)) == {
        ("LED", "turn_off", "R07"),
        ("FAN", "turn_off", "R07"),
    }
    snap = room(state="occupied", light="on", fan="on", in_lecture=False, motion_min_ago=4)
    assert evaluate(snap, RULES) == []


def test_lower_priority_number_wins():
    # Occupied after hours with dark room: R07 (45) beats R05 (50) and R06 (51)
    snap = room(light="on", fan="on", lux=100, temp=30, in_lecture=False, motion_min_ago=6)
    assert actions(evaluate(snap, RULES)) == {
        ("LED", "turn_off", "R07"),
        ("FAN", "turn_off", "R07"),
    }
    # With R07 last, R05 and R06 win and keep both devices on
    swapped = [replace(r, priority=99) if r.code == "R07" else r for r in RULES]
    assert evaluate(snap, swapped) == []


def test_override_suppresses_decision():
    [d] = evaluate(room(state="vacant", light="on", led_override="on"), RULES)
    assert d.action == "turn_off"
    assert d.executed is False
    assert d.suppressed_by == "override_active"


def test_min_toggle_interval_suppresses_fan():
    snap = room(temp=27, fan_changed_at=NOW - timedelta(seconds=59))
    [d] = evaluate(snap, RULES)
    assert (d.executed, d.suppressed_by) == (False, "min_toggle_interval")
    [d] = evaluate(room(temp=27, fan_changed_at=NOW - timedelta(seconds=60)), RULES)
    assert (d.executed, d.suppressed_by) == (True, None)


def test_decision_carries_inputs_and_resolved_params():
    snap = room(state="vacant", light="on", room_code="KORIDOR", motion_min_ago=4)
    [d] = [d for d in evaluate(snap, RULES) if d.device_code == "KORIDOR-LED-1"]
    assert d.rule_code == "R01"
    assert d.rule_version == 1
    assert d.params == {"vacancy_timeout_min": 3, "lecture_vacancy_timeout_min": 15}
    assert d.inputs["occupancy_state"] == "vacant"
    assert d.inputs["minutes_since_motion"] == 4.0
    assert d.inputs["device_state"] == "on"
    assert d.inputs["in_lecture"] is True
