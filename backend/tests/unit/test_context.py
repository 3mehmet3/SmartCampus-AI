import json
from pathlib import Path

import pytest

from advisor.templates import template_explanation
from advisor.validate import validate_explanation
from simulator.context import decision_record, suggestion_context
from simulator.offline import run
from simulator.scenario import load_scenario
from smartcore.campus import load_campus
from smartcore.menu import menu_json
from smartcore.types import RoomMetrics

MINI = {
    "name": "mini",
    "date": "2026-12-16",
    "start": "09:00",
    "end": "09:30",
    "step_s": 10,
    "people": {"AMFI": [{"enter": "09:02", "leave": "09:12", "count": 30}]},
    "daylight_lux": {"AMFI": [["09:00", 60], ["09:30", 60]]},
    "temperature_c": {"AMFI": [["09:00", 27.0], ["09:30", 27.0]]},
    "motion_prob_per_step": 0.35,
}
RAW_KEYS = {"people", "motion", "lux", "temperature_c", "readings", "steps", "decisions", "inputs"}


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    path = Path(tmp_path_factory.mktemp("ctx")) / "mini.json"
    path.write_text(json.dumps(MINI), encoding="utf-8")
    campus = load_campus()
    return run(load_scenario(path, campus.timezone), "smart", 42, campus=campus)


def all_keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in all_keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in all_keys(v)}
    return set()


def test_context_has_no_raw_readings(result):
    rules = {r.code: r for r in load_campus().rules}
    ctx = suggestion_context(result.report, rules)

    assert set(ctx) == {"metrics", "params", "menu"}
    assert ctx["metrics"] == result.report
    assert ctx["metrics"] is not result.report
    assert ctx["params"] == {code: dict(rule.params) for code, rule in rules.items()}
    assert ctx["params"]["R01"]["by_room"]["KORIDOR"] == {"vacancy_timeout_min": 3}
    assert ctx["menu"] == menu_json(rules)

    assert not all_keys(ctx) & RAW_KEYS
    for room in [*ctx["metrics"]["rooms"].values(), ctx["metrics"]["total"]]:
        assert set(room) == set(RoomMetrics.__annotations__)
    assert len(json.dumps(ctx)) < 4000

    ctx["params"]["R01"]["by_room"]["KORIDOR"]["vacancy_timeout_min"] = 99
    assert rules["R01"].params["by_room"]["KORIDOR"]["vacancy_timeout_min"] == 3


def test_decision_record_from_offline_decision(result):
    timed = next(td for td in result.decisions if td.decision.room_code == "AMFI")
    record = decision_record(timed.decision, timed.at, decision_id=3)

    assert record["decision_id"] == 3
    assert record["evaluated_at"] == timed.at.isoformat()
    assert record["device_code"] == timed.decision.device_code
    assert record["inputs"] == dict(timed.decision.inputs)
    assert record["params"] == dict(timed.decision.params)
    json.dumps(record)
    explanation = template_explanation(record)
    assert validate_explanation(explanation, record) == explanation
