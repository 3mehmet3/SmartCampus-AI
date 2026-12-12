import json
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from advisor.client import OpenRouterClient
from simulator.__main__ import main
from simulator.manual import load_chart
from simulator.scenario import load_scenario
from simulator.story import (
    AFTER,
    BEFORE,
    before_after,
    comparison_table,
    load_state,
    revert_change,
    story,
)
from smartcore.campus import load_campus
from smartcore.menu import apply_value
from smartcore.types import StaleChange
from tests.fakes import ScriptedLLM

TZ = "Europe/Istanbul"
MINI = {
    "name": "mini",
    "date": "2026-12-16",
    "start": "09:00",
    "end": "09:50",
    "step_s": 10,
    "people": {
        "AMFI": [{"enter": "09:02", "leave": "09:35", "count": 30, "still": [["09:05", "09:25"]]}]
    },
    "daylight_lux": {"AMFI": [["09:00", 60], ["09:50", 60]]},
    "temperature_c": {"AMFI": [["09:00", 22.0], ["09:50", 22.0]]},
    "motion_prob_per_step": 0.35,
}
CHART = {
    "name": "mini-manual",
    "presses": [
        {"at": "09:01", "device": "AMFI-LED-1", "state": "on"},
        {"at": "09:48", "device": "AMFI-LED-1", "state": "off"},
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


NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


def raise_timeout(campus, smart) -> str:
    amfi = smart["rooms"]["AMFI"]
    suggestion = {
        "rule_code": "R01",
        "room_code": "AMFI",
        "param": "lecture_vacancy_timeout_min",
        "current_value": 15,
        "proposed_value": 25,
        "rationale": "Ders sırasında AMFI'de öğrenciler hareketsizken ışık kapandı.",
        "evidence": [
            {"metric": "false_off_count", "room_code": "AMFI", "value": amfi["false_off_count"]}
        ],
        "expected_effect": "Ders sırasında hatalı kapatma azalır.",
    }
    return json.dumps({"suggestions": [suggestion]}, ensure_ascii=False)


async def test_story_runs_full_loop_with_scripted_llm(setup, tmp_path):
    campus, scenario, chart = setup
    _, smart = before_after(scenario, 42, chart, campus, campus.rules)
    assert smart["rooms"]["AMFI"]["false_off_count"] >= 1
    llm = ScriptedLLM(raise_timeout(campus, smart))
    asked, said = [], []

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return "e"

    state = tmp_path / "runs"
    report = await story(scenario, 42, chart, campus, llm, state, ask, said.append, lambda: NOW)

    assert asked == ["Onaylıyor musunuz? (e/h) "]
    assert [c["label"] for c in report["columns"]] == ["Manuel", BEFORE, AFTER]
    _, before, after = report["columns"]
    assert after["savings_pct"] is not None
    assert after["false_off_count"] < before["false_off_count"]
    assert said[-1] == comparison_table(report)
    assert any("Öneri #1: R01 lecture_vacancy_timeout_min (AMFI) 15 → 25" in s for s in said)
    effect = said[said.index(next(s for s in said if s.startswith("Öneri #1"))) + 1]
    assert effect.startswith("Simülasyonda ölçülen etki (mini, seed 42)")
    assert effect.endswith("iyileştirir")

    rules, changes = load_state(state, campus)
    assert rules["R01"].version == 2
    assert rules["R01"].params["by_room"]["AMFI"] == {"lecture_vacancy_timeout_min": 25}
    [change] = changes
    assert (change.id, change.approved_at, change.old_params) == (1, NOW, campus.rules[0].params)

    rule = revert_change(state, campus, 1, NOW)
    assert rule.version == 3
    assert rule.params == campus.rules[0].params
    rules, [change] = load_state(state, campus)
    assert rules["R01"].params == campus.rules[0].params
    assert change.reverted_at == NOW
    with pytest.raises(StaleChange):
        revert_change(state, campus, 1, NOW)


async def test_story_rejected_suggestion_keeps_params(setup, tmp_path):
    campus, scenario, chart = setup
    _, smart = before_after(scenario, 42, chart, campus, campus.rules)
    llm = ScriptedLLM(raise_timeout(campus, smart))
    state = tmp_path / "runs"
    report = await story(
        scenario, 42, chart, campus, llm, state, lambda _: "h", lambda _: None, lambda: NOW
    )
    assert [c["label"] for c in report["columns"]] == ["Manuel", BEFORE]
    rules, [change] = load_state(state, campus)
    assert rules["R01"] == next(r for r in campus.rules if r.code == "R01")
    assert change.rejected_at == NOW


async def test_story_without_key_completes(setup, tmp_path):
    campus, scenario, chart = setup
    client = OpenRouterClient(None, "m", [], 5, 40, lambda: NOW.date())
    said = []
    report = await story(
        scenario, 42, chart, campus, client, tmp_path / "runs", input, said.append, lambda: NOW
    )
    assert [c["label"] for c in report["columns"]] == ["Manuel", BEFORE]
    assert said[-1] == "Öneri üretilemedi (disabled)"
    assert not (tmp_path / "runs").exists()


def test_cli_revert_unknown_change(tmp_path, capsys):
    assert main(["revert", "7", "--state", str(tmp_path)]) == 2
    assert "no rule change #7" in capsys.readouterr().err
