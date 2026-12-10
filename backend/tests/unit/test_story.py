import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from simulator.manual import load_chart
from simulator.scenario import load_scenario
from simulator.story import AFTER, BEFORE, before_after, comparison_table
from smartcore.campus import load_campus
from smartcore.menu import apply_value

TZ = "Europe/Istanbul"
MINI = {
    "name": "mini",
    "date": "2026-12-16",
    "start": "09:00",
    "end": "09:40",
    "step_s": 10,
    "people": {"AMFI": [{"enter": "09:02", "leave": "09:20", "count": 30}]},
    "daylight_lux": {"AMFI": [["09:00", 60], ["09:40", 60]]},
    "temperature_c": {"AMFI": [["09:00", 22.0], ["09:40", 22.0]]},
    "motion_prob_per_step": 0.35,
}
CHART = {
    "name": "mini-manual",
    "presses": [
        {"at": "09:01", "device": "AMFI-LED-1", "state": "on"},
        {"at": "09:38", "device": "AMFI-LED-1", "state": "off"},
    ],
}


@pytest.fixture
def setup(tmp_path: Path):
    (tmp_path / "mini.json").write_text(json.dumps(MINI), encoding="utf-8")
    (tmp_path / "mini.manual.json").write_text(json.dumps(CHART), encoding="utf-8")
    campus = load_campus()
    scenario = load_scenario(tmp_path / "mini.json", TZ)
    chart = load_chart(tmp_path / "mini.manual.json", date(2026, 12, 16), TZ)
    return campus, scenario, chart


def shorter_timeout(campus, minutes: float):
    def change(r):
        params = apply_value(r.params, None, "lecture_vacancy_timeout_min", minutes)
        return replace(r, params=params, version=r.version + 1)

    return [change(r) if r.code == "R01" else r for r in campus.rules]


def test_before_after_table_has_three_columns_and_savings(setup):
    campus, scenario, chart = setup
    after_rules = shorter_timeout(campus, 8)
    report, smart = before_after(scenario, 42, chart, campus, campus.rules, after_rules)

    labels = [c["label"] for c in report["columns"]]
    assert labels == ["Manuel", BEFORE, AFTER]
    manual, before, after = report["columns"]
    assert manual["savings_pct"] is None
    assert before["savings_pct"] is not None and after["savings_pct"] is not None
    assert before["energy_wh_estimated"] == smart["total"]["energy_wh_estimated"]
    assert after["energy_wh_estimated"] < before["energy_wh_estimated"]
    assert after["savings_pct"] > before["savings_pct"]

    table = comparison_table(report)
    lines = table.splitlines()
    assert lines[0] == "mini seed=42"
    assert all(label in lines[1] for label in labels)
    assert [line.split("  ")[0].strip() for line in lines[2:]] == [
        "Enerji (Wh, tahmini)",
        "Tasarruf (%)",
        "Hatalı kapatma",
        "Boşken açık (dk)",
    ]
    assert lines[3].split()[2] == "-"
    assert format(after["savings_pct"], "g").replace(".", ",") in lines[3]


def test_same_seed_same_table(setup):
    campus, scenario, chart = setup
    a, _ = before_after(scenario, 7, chart, campus, campus.rules)
    b, _ = before_after(scenario, 7, chart, campus, campus.rules)
    assert a == b
    assert [c["label"] for c in a["columns"]] == ["Manuel", BEFORE]
