import json
from datetime import UTC, date, datetime, timedelta

from advisor.client import OpenRouterClient
from advisor.service import SUGGEST_SYSTEM, explain, suggest
from smartcore.engine import evaluate
from smartcore.menu import MENU
from smartcore.types import DeviceSnapshot, OccupancyStatus, RoomMetrics, RoomSnapshot
from tests.fakes import RULES, ScriptedLLM, record_from, sample_context

NOW = datetime(2026, 12, 16, 7, 30, tzinfo=UTC)
SNAPSHOT = RoomSnapshot(
    room_code="AMFI",
    now=NOW,
    mode="smart",
    in_lecture=True,
    occupancy=OccupancyStatus("vacant", NOW, NOW - timedelta(minutes=16), NOW),
    lux=210,
    temperature_c=24.1,
    devices=(DeviceSnapshot("AMFI-LED-1", "light", "on", None),),
)
[DECISION] = evaluate(SNAPSHOT, RULES.values())
RECORD = record_from(DECISION, NOW, decision_id=4812)


def no_key_client() -> OpenRouterClient:
    today = date(2026, 12, 16)
    return OpenRouterClient(None, "google/gemma-4-26b-a4b-it:free", [], 5, 40, lambda: today)


async def test_explanation_with_unknown_number_falls_back_to_template():
    grounded = {
        "summary": "AMFI'de ışık kapatıldı çünkü 16 dakikadır hareket yoktu.",
        "reasons": ["Ders sırasında boş sayılma süresi 15 dakika."],
        "data_gaps": [],
    }
    invented = {**grounded, "reasons": ["Bu karar yaklaşık 2,8 Wh tasarruf sağladı."]}
    llm = ScriptedLLM(json.dumps(grounded, ensure_ascii=False), json.dumps(invented))

    ok = await explain(RECORD, llm)
    assert ok["output_source"] == "llm"
    assert ok["explanation"] == grounded
    assert ok["call"]["status"] == "success"
    assert ok["call"]["requested_model"] == "scripted/model"

    fallback = await explain(RECORD, llm)
    assert fallback["output_source"] == "template"
    assert fallback["call"]["status"] == "validation_failed"
    assert "2,8" in fallback["call"]["error_message"]
    assert fallback["explanation"]["summary"].startswith("AMFI odasında ışık kapatıldı")


async def test_no_key_explanation_is_template():
    result = await explain(RECORD, no_key_client())
    assert result["output_source"] == "template"
    assert result["call"]["status"] == "disabled"
    assert result["call"]["output_source"] == "template"
    assert result["call"]["context"]["decision_id"] == 4812
    assert len(result["call"]["context_hash"]) == 64


async def test_no_key_suggestions_unavailable():
    result = await suggest(sample_context(), RULES, no_key_client())
    assert result["status"] == "unavailable"
    assert result["message"] == "Öneri üretilemedi"
    assert result["accepted"] == []
    assert result["call"]["status"] == "disabled"
    assert result["call"]["output_source"] == "none"
    assert result["call"]["capability"] == "recommendation"

    llm = ScriptedLLM("bu JSON değil")
    result = await suggest(sample_context(), RULES, llm)
    assert (result["status"], result["call"]["status"]) == ("unavailable", "validation_failed")


async def test_suggestions_split_accepted_and_rejected():
    good = {
        "rule_code": "R01",
        "room_code": "AMFI",
        "param": "lecture_vacancy_timeout_min",
        "current_value": 15,
        "proposed_value": 25,
        "rationale": "AMFI'de 2 hatalı kapatma var.",
        "evidence": [{"metric": "false_off_count", "room_code": "AMFI", "value": 2}],
        "expected_effect": "Hatalı kapatma azalır.",
    }
    bad = {**good, "rule_code": "R05", "param": "lux_on_below"}
    bad.update(current_value=300, proposed_value=50)
    llm = ScriptedLLM("```json\n" + json.dumps({"suggestions": [good, bad]}) + "\n```")
    result = await suggest(sample_context(), RULES, llm)
    assert result["status"] == "ok"
    assert [s["proposed_value"] for s in result["accepted"]] == [25.0]
    [rejected] = result["rejected"]
    assert "not in [100, 600]" in rejected["reason"]
    assert result["call"]["output_source"] == "llm"
    [(system, user, _)] = llm.calls
    assert "menu" in user and "proposed_value" in system


async def test_diagnosis_goes_to_the_model_and_changes_the_hash():
    answer = json.dumps({"suggestions": []})
    llm = ScriptedLLM(answer, answer)
    causes = {"false_off_causes": [{"room_code": "AMFI", "rule_code": "R05", "count": 2}]}
    await suggest(sample_context(), RULES, llm)
    result = await suggest(sample_context(), RULES, llm, causes)
    [(_, plain, plain_hash), (_, user, user_hash)] = llm.calls
    assert '"diagnosis"' not in plain and '"rule_code": "R05"' in user
    assert plain_hash != user_hash
    assert result["call"]["context"]["diagnosis"] == causes


def test_suggest_prompt_names_every_metric_and_menu_param():
    for metric in RoomMetrics.__annotations__:
        assert metric in SUGGEST_SYSTEM
    for rule_code, params in MENU.items():
        assert rule_code in SUGGEST_SYSTEM
        for param in params:
            assert param in SUGGEST_SYSTEM
