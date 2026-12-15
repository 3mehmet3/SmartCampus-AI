from datetime import UTC, datetime, timedelta

import pytest

from smartcore.campus import load_campus
from smartcore.rule_changes import StaleChange, approve, propose, rebase, reject, revert
from smartcore.types import Suggestion

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
R01 = next(r for r in load_campus().rules if r.code == "R01")


def suggestion(room_code, value) -> Suggestion:
    return {
        "rule_code": "R01",
        "room_code": room_code,
        "param": "lecture_vacancy_timeout_min",
        "current_value": 15,
        "proposed_value": value,
        "rationale": "Amfide öğrenciler uzun süre hareketsiz kalıyor.",
        "evidence": [{"metric": "false_off_count", "room_code": "AMFI", "value": 2}],
        "expected_effect": "Hatalı kapatma azalır.",
    }


def test_approve_bumps_version_and_stores_old():
    change = propose(R01, suggestion("AMFI", 25), change_id=1)
    assert change.approved_at is None
    rule, change = approve(R01, change, NOW)
    assert rule.version == R01.version + 1
    assert rule.params["by_room"]["AMFI"] == {"lecture_vacancy_timeout_min": 25}
    assert rule.params["lecture_vacancy_timeout_min"] == 15
    assert change.old_params == dict(R01.params)
    assert change.approved_at == NOW
    with pytest.raises(StaleChange):
        approve(rule, change, NOW)


def test_revert_restores_old_params():
    rule, change = approve(R01, propose(R01, suggestion(None, 20), 1), NOW)
    assert rule.params["lecture_vacancy_timeout_min"] == 20
    rule, change = revert(rule, change, NOW + timedelta(minutes=5))
    assert dict(rule.params) == dict(R01.params)
    assert rule.version == R01.version + 2
    assert change.reverted_at == NOW + timedelta(minutes=5)
    with pytest.raises(StaleChange):
        revert(rule, change, NOW)


def test_approve_stale_raises():
    first = propose(R01, suggestion(None, 20), 1)
    second = propose(R01, suggestion("AMFI", 25), 2)
    rule, _ = approve(R01, first, NOW)
    with pytest.raises(StaleChange):
        approve(rule, second, NOW)
    rejected = reject(second, NOW)
    assert rejected.rejected_at == NOW
    with pytest.raises(StaleChange):
        reject(rejected, NOW)


def test_revert_after_newer_change_raises():
    rule, first = approve(R01, propose(R01, suggestion(None, 20), 1), NOW)
    rule, second = approve(rule, propose(rule, suggestion("AMFI", 25), 2), NOW)
    with pytest.raises(StaleChange):
        revert(rule, first, NOW)
    rule, _ = revert(rule, second, NOW)
    rule, _ = revert(rule, first, NOW)
    assert dict(rule.params) == dict(R01.params)


def test_changes_to_different_rooms_approve_one_after_another():
    amfi = propose(R01, suggestion("AMFI", 25), 1)
    lab = propose(R01, suggestion("LAB", 30), 2)
    rule, amfi = approve(R01, amfi, NOW)
    rule, lab = approve(rule, lab, NOW)
    assert rule.params["by_room"]["AMFI"] == {"lecture_vacancy_timeout_min": 25}
    assert rule.params["by_room"]["LAB"] == {"lecture_vacancy_timeout_min": 30}
    assert rule.version == R01.version + 2
    assert lab.old_params == amfi.new_params
    with pytest.raises(StaleChange):
        revert(rule, amfi, NOW)
    rule, _ = revert(rule, lab, NOW)
    rule, _ = revert(rule, amfi, NOW)
    assert dict(rule.params) == dict(R01.params)


def test_change_to_the_same_setting_stays_stale():
    first = propose(R01, suggestion("AMFI", 25), 1)
    second = propose(R01, suggestion("AMFI", 30), 2)
    rule, _ = approve(R01, first, NOW)
    with pytest.raises(StaleChange):
        rebase(rule, second)
    with pytest.raises(StaleChange):
        approve(rule, second, NOW)
