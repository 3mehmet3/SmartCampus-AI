import json

from advisor.validate import parse_json, validate_suggestions
from tests.fakes import RULES, sample_context

CTX = sample_context()


def suggestion(**changes) -> dict:
    base = {
        "rule_code": "R01",
        "room_code": "AMFI",
        "param": "lecture_vacancy_timeout_min",
        "current_value": 15,
        "proposed_value": 25,
        "rationale": "AMFI'de derste 2 hatalı kapatma var; öğrenciler 15 dakikadan uzun "
        "kıpırdamıyor.",
        "evidence": [{"metric": "false_off_count", "room_code": "AMFI", "value": 2}],
        "expected_effect": "AMFI'de hatalı kapatma azalır, boşken açık kalma biraz artar.",
    }
    return {**base, **changes}


def check(item: dict) -> tuple[list, list]:
    return validate_suggestions({"suggestions": [item]}, CTX, RULES)


def rejected_reason(item: dict) -> str:
    accepted, rejected = check(item)
    assert accepted == []
    [r] = rejected
    return r["reason"]


def test_accepts_turkish_decimal_comma():
    item = suggestion(
        rationale="AMFI'de boşken açık kalma 12,5 dakika, toplamda 38,7 dakika.",
        evidence=[{"metric": "vacant_on_minutes", "room_code": "TOTAL", "value": 38.7}],
        expected_effect="Toplam 24,37 Wh tüketim biraz artabilir; yeni değer 25 dakika.",
    )
    text = "```json\n" + json.dumps({"suggestions": [item]}) + "\n```"
    accepted, rejected = validate_suggestions(parse_json(text), CTX, RULES)
    assert rejected == []
    [s] = accepted
    assert (s["room_code"], s["current_value"], s["proposed_value"]) == ("AMFI", 15.0, 25.0)


def test_parse_ignores_a_note_after_the_json():
    text = '```json\n{"suggestions": []}\n```\n\n*Not: KORIDOR için öneri yok.*'
    assert parse_json(text) == {"suggestions": []}
    assert parse_json('Cevap: {"a": 1} bitti') == {"a": 1}


def test_rejects_out_of_range():
    assert "not in [10, 40]" in rejected_reason(suggestion(proposed_value=45))


def test_rejects_dependent_bound_violation():
    item = suggestion(
        rule_code="R05",
        room_code=None,
        param="lux_off_above",
        current_value=500,
        proposed_value=350,
        rationale="LAB ışığı gün ışığında açık kalıyor.",
        expected_effect="LAB'da enerji azalır.",
    )
    assert "lux_off_above" in rejected_reason(item)


def test_rejects_param_not_in_menu():
    item = suggestion(param="stale_after_s", current_value=120, proposed_value=60)
    assert "not in the menu" in rejected_reason(item)


def test_rejects_unknown_rule():
    assert "unknown rule R02" in rejected_reason(suggestion(rule_code="R02"))


def test_rejects_evidence_value_not_in_context():
    item = suggestion(evidence=[{"metric": "false_off_count", "room_code": "AMFI", "value": 4}])
    assert "not in context" in rejected_reason(item)
    item = suggestion(evidence=[{"metric": "co2_ppm", "room_code": "AMFI", "value": 2}])
    assert "unknown metric" in rejected_reason(item)


def test_rejects_number_in_rationale():
    # 30 is a menu bound in the context, but no metric or param is 30 (V16)
    reason = rejected_reason(suggestion(rationale="Bu değişiklik %30 tasarruf sağlar."))
    assert "numbers not in context: 30" in reason
    reason = rejected_reason(suggestion(expected_effect="Simülasyon seed 42 ile koşuldu."))
    assert "numbers not in context: 42" in reason
    reason = rejected_reason(suggestion(rationale="16 Aralık 2026 günü AMFI'de sorun var."))
    assert "numbers not in context: 16, 2026" in reason


def test_accepts_metric_and_param_values_in_rationale():
    item = suggestion(
        rationale="AMFI'de 2 hatalı kapatma ve 8,43 Wh tüketim var; LAB 18,7 dakika boşken açık.",
        expected_effect="Ders içi süre 15 dakikadan 25 dakikaya çıkar; R01 kuralı etkilenir.",
    )
    accepted, rejected = check(item)
    assert rejected == []
    assert len(accepted) == 1


def test_rejects_wrong_current_value():
    assert "current_value 10" in rejected_reason(suggestion(current_value=10))
    accepted, rejected = validate_suggestions({"suggestions": [suggestion()]}, CTX, RULES)
    assert len(accepted) == 1 and rejected == []
