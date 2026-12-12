from pathlib import Path

import pytest

from simulator.effect import measure_change, smart_report, verdict
from simulator.scenario import load_scenario
from smartcore.campus import load_campus
from smartcore.menu import apply_value

CAMPUS = load_campus()
RULES = {r.code: r for r in CAMPUS.rules}
DEMO = load_scenario(
    Path(__file__).resolve().parents[2] / "simulator" / "scenarios" / "demo.json",
    CAMPUS.timezone,
)


def m(wh, false_off, vacant):
    return {"energy_wh_estimated": wh, "false_off_count": false_off, "vacant_on_minutes": vacant}


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        (m(15.69, 1, 40.7), m(15.99, 0, 40.7), "better"),
        (m(15.69, 0, 40.7), m(10.0, 1, 10.0), "worse"),
        (m(15.69, 1, 40.7), m(15.60, 1, 38.0), "better"),
        (m(15.69, 1, 40.7), m(16.16, 1, 52.7), "worse"),
        (m(15.69, 1, 40.7), m(15.69, 1, 40.7), "neutral"),
        (m(15.69, 1, 40.7), m(15.695, 1, 40.0), "better"),
        (m(15.69, None, 40.7), m(15.69, None, 40.7), "neutral"),
    ],
)
def test_verdict_puts_false_offs_before_energy(before, after, expected):
    assert verdict(before, after) == expected


def change(code, room, param, value):
    old = RULES[code].params
    return code, old, apply_value(old, room, param, value)


def measure(code, room, param, value, before=None):
    rule_code, old, new = change(code, room, param, value)
    return measure_change(DEMO, 42, CAMPUS, CAMPUS.rules, rule_code, old, new, before)


def test_longer_lecture_timeout_in_amfi_removes_the_false_off():
    effect = measure("R01", "AMFI", "lecture_vacancy_timeout_min", 25)
    assert (effect["scenario"], effect["seed"]) == ("demo", 42)
    assert (effect["before"]["false_off_count"], effect["after"]["false_off_count"]) == (1, 0)
    assert effect["verdict"] == "better"


def test_longer_corridor_timeout_is_worse():
    effect = measure("R01", "KORIDOR", "vacancy_timeout_min", 5)
    assert effect["after"]["vacant_on_minutes"] > effect["before"]["vacant_on_minutes"]
    assert effect["verdict"] == "worse"


def test_unused_default_timeout_is_neutral_and_reuses_before():
    before = smart_report(DEMO, 42, CAMPUS, CAMPUS.rules)
    effect = measure("R01", None, "vacancy_timeout_min", 8, before=before)
    assert effect["before"] == effect["after"]
    assert effect["verdict"] == "neutral"
