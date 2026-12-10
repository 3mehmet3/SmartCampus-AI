import csv
import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from simulator.__main__ import main
from simulator.manual import load_chart, states_at
from simulator.offline import run
from simulator.scenario import load_scenario
from smartcore.campus import load_campus

TZ = "Europe/Istanbul"
DAY = date(2026, 12, 16)
DEMO = Path(__file__).resolve().parents[2] / "simulator" / "scenarios" / "demo.json"
MINI = {
    "name": "mini",
    "date": "2026-12-16",
    "start": "09:00",
    "end": "09:30",
    "step_s": 10,
    "people": {
        "AMFI": [{"enter": "09:02", "leave": "09:25", "count": 30, "still": [["09:10", "09:12"]]}],
        "KORIDOR": [{"enter": "09:00", "leave": "09:02", "count": 30}],
    },
    "daylight_lux": {"AMFI": [["09:00", 60], ["09:30", 60]]},
    "temperature_c": {"AMFI": [["09:00", 27.0], ["09:30", 27.0]]},
    "motion_prob_per_step": 0.35,
}
CHART = {
    "name": "mini-manual",
    "presses": [
        {"at": "09:01", "device": "AMFI-LED-1", "state": "on"},
        {"at": "09:05", "device": "AMFI-FAN-1", "state": "on"},
        {"at": "09:26", "device": "AMFI-LED-1", "state": "off"},
    ],
}


def write_json(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def scenario(tmp_path):
    return load_scenario(write_json(tmp_path / "mini.json", MINI), TZ)


@pytest.fixture
def chart(tmp_path):
    return load_chart(write_json(tmp_path / "mini.manual.json", CHART), DAY, TZ)


def test_same_seed_same_metrics(scenario):
    a = run(scenario, "smart", 7)
    b = run(scenario, "smart", 7)
    assert a.report == b.report
    assert a.steps == b.steps
    assert a.decisions == b.decisions


def test_different_seed_changes_trace(scenario):
    a = run(scenario, "smart", 1)
    b = run(scenario, "smart", 2)
    assert [d.decision.inputs for d in a.decisions] != [d.decision.inputs for d in b.decisions]


def test_demo_scenario_produces_false_off():
    report = run(load_scenario(DEMO, TZ), "smart", 42).report
    assert report["rooms"]["AMFI"]["false_off_count"] > 0
    assert report["total"]["false_off_count"] > 0


def test_manual_mode_follows_chart(scenario, chart):
    result = run(scenario, "manual", 7, chart=chart)
    assert result.decisions == ()
    amfi = [s for s in result.steps if s.room_code == "AMFI"]
    assert len(amfi) == 30 * 6
    for s in amfi:
        assert s.device_states == states_at(chart, ["AMFI-LED-1", "AMFI-FAN-1"], s.at)
    assert all(
        s.device_states == {"KORIDOR-LED-1": "off"}
        for s in result.steps
        if s.room_code == "KORIDOR"
    )


def test_manual_mode_needs_chart(scenario):
    with pytest.raises(ValueError):
        run(scenario, "manual", 7)


def test_run_writes_metrics_ground_truth_and_decisions(scenario, tmp_path):
    out = tmp_path / "runs" / "smart"
    result = run(scenario, "smart", 7, out)

    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert metrics == result.report
    assert metrics["source"] == "simulation"
    assert metrics["mode"] == "smart"
    assert metrics["scenario"] == "mini"
    assert metrics["seed"] == 7
    assert metrics["period_start"] == "2026-12-16T06:00:00+00:00"
    assert metrics["period_end"] == "2026-12-16T06:30:00+00:00"
    assert metrics["rule_versions"] == {"R01": 1, "R07": 1, "R05": 1, "R06": 1}

    with (out / "ground_truth.csv").open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["at", "room_code", "people"]
    assert len(rows) - 1 == len(result.steps) == 30 * 6 * 4
    assert ["2026-12-16T06:05:00+00:00", "AMFI", "30"] in rows

    lines = (out / "decisions.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(result.decisions) > 0
    first = json.loads(lines[0])
    assert first["at"] == result.decisions[0].at.isoformat()
    assert {"device_code", "action", "rule_code", "executed", "inputs", "params"} <= first.keys()


def test_rules_are_a_parameter_and_repeated_suppression_logged_once(tmp_path):
    campus = load_campus()
    rules = tuple(
        replace(r, params={**r.params, "vacancy_timeout_min": 0.5, "by_room": {}})
        if r.code == "R01"
        else replace(r, params={**r.params, "min_toggle_interval_s": 300})
        if r.code == "R06"
        else r
        for r in campus.rules
    )
    scenario = load_scenario(
        write_json(
            tmp_path / "fan.json",
            {
                "name": "fan",
                "date": "2026-12-16",
                "start": "09:00",
                "end": "09:15",
                "step_s": 10,
                "people": {"LAB": [{"enter": "09:00", "leave": "09:01", "count": 5}]},
                "daylight_lux": {"LAB": [["09:00", 1000], ["09:15", 1000]]},
                "temperature_c": {"LAB": [["09:00", 30.0], ["09:15", 30.0]]},
                "motion_prob_per_step": 1.0,
            },
        ),
        TZ,
    )
    result = run(scenario, "smart", 7, campus=campus, rules=rules)

    fan = [d for d in result.decisions if d.decision.device_code == "LAB-FAN-1"]
    assert [(d.decision.action, d.decision.suppressed_by) for d in fan] == [
        ("turn_on", None),
        ("turn_off", "min_toggle_interval"),
        ("turn_off", None),
    ]
    assert (fan[2].at - fan[0].at).total_seconds() == 300
    assert fan[0].decision.params["min_toggle_interval_s"] == 300


def write_mini(tmp_path, placeholder=False):
    scenario_path = write_json(tmp_path / "mini.json", MINI)
    write_json(tmp_path / "mini.manual.json", {**CHART, "placeholder": placeholder})
    return scenario_path


def cli_run(mode, scenario_path, out, seed=7):
    args = ["run", "--mode", mode, "--scenario", str(scenario_path), "--seed", str(seed)]
    return main([*args, "--out", str(out)])


def test_smart_and_manual_write_metrics_json(tmp_path):
    scenario_path = write_mini(tmp_path)
    assert cli_run("smart", scenario_path, tmp_path / "smart") == 0
    assert cli_run("manual", scenario_path, tmp_path / "manual") == 0

    smart = json.loads((tmp_path / "smart" / "metrics.json").read_text(encoding="utf-8"))
    manual = json.loads((tmp_path / "manual" / "metrics.json").read_text(encoding="utf-8"))
    assert (smart["mode"], manual["mode"]) == ("smart", "manual")
    assert smart["scenario"] == manual["scenario"] == "mini"
    assert smart["seed"] == manual["seed"] == 7
    assert manual["total"]["energy_wh_estimated"] > 0


def test_cli_same_args_same_metrics_json(tmp_path):
    scenario_path = write_mini(tmp_path)
    cli_run("smart", scenario_path, tmp_path / "a")
    cli_run("smart", scenario_path, tmp_path / "b")
    a = (tmp_path / "a" / "metrics.json").read_bytes()
    assert a == (tmp_path / "b" / "metrics.json").read_bytes()


def test_cli_default_chart_and_out(tmp_path, monkeypatch, capsys):
    (tmp_path / "scenarios").mkdir()
    scenario_path = write_mini(tmp_path / "scenarios", placeholder=True)
    monkeypatch.chdir(tmp_path)
    assert main(["run", "--mode", "manual", "--scenario", str(scenario_path)]) == 0

    out = tmp_path / "runs" / "mini-manual-42"
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["seed"] == 42
    assert metrics["total"]["toggle_count"] == 3
    captured = capsys.readouterr()
    assert "placeholder" in captured.err
    assert f"out: {Path('runs', 'mini-manual-42')}" in captured.out


def test_cli_manual_without_chart_fails(tmp_path, capsys):
    scenario_path = write_json(tmp_path / "mini.json", MINI)
    assert cli_run("manual", scenario_path, tmp_path / "out") == 2
    assert "mini.manual.json" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
