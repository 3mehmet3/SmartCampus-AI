from datetime import UTC, datetime, timedelta

from advisor.templates import template_explanation
from advisor.validate import validate_explanation
from smartcore.engine import evaluate
from smartcore.types import DeviceSnapshot, OccupancyStatus, RoomSnapshot
from tests.fakes import RULES, record_from

NOW = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)


def snapshot(state, light, fan, lux, temp, in_lecture=True, motion_min_ago=1.0, **kw):
    return RoomSnapshot(
        room_code="AMFI",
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
            DeviceSnapshot("AMFI-LED-1", "light", light, None, kw.get("led_override")),
            DeviceSnapshot("AMFI-FAN-1", "fan", fan, kw.get("fan_changed_at")),
        ),
    )


CASES = [
    snapshot("vacant", "on", "on", 210, 24.1, motion_min_ago=16.5),  # R01 + R06 vacant
    snapshot("occupied", "off", "off", 180, 27.3),  # R05 on + R06 on
    snapshot("occupied", "on", "on", 640.5, 22.4),  # R05 off + R06 off
    snapshot("unknown", "on", "on", None, None, in_lecture=False, motion_min_ago=7),  # R07
    snapshot("vacant", "on", "off", 210, 24.1, led_override="on"),  # override
    snapshot("occupied", "off", "off", 400, 27, fan_changed_at=NOW - timedelta(seconds=20)),
]


def test_template_for_every_rule_is_grounded():
    seen = set()
    for snap in CASES:
        for decision in evaluate(snap, RULES.values()):
            record = record_from(decision, NOW, decision_id=7)
            explanation = template_explanation(record)
            assert validate_explanation(explanation, record) == explanation, explanation
            assert explanation["summary"].startswith("AMFI odasında")
            seen.add((decision.rule_code, decision.action, decision.suppressed_by))
    assert {code for code, _, _ in seen} == {"R01", "R05", "R06", "R07"}
    assert ("R01", "turn_off", "override_active") in seen
    assert ("R06", "turn_on", "min_toggle_interval") in seen


def test_template_wording_and_data_gaps():
    [decision, _] = evaluate(CASES[3], RULES.values())
    explanation = template_explanation(record_from(decision, NOW))
    assert explanation["summary"] == (
        "AMFI odasında ışık kapatıldı: ders saati dışında 7 dakikadır hareket yok; "
        "5 dakikalık süre doldu."
    )
    assert explanation["data_gaps"] == [
        "Hareket sensöründen güncel veri gelmiyor.",
        "Işık seviyesi verisi yok.",
        "Sıcaklık verisi yok.",
    ]
    [decision] = evaluate(CASES[4], RULES.values())
    explanation = template_explanation(record_from(decision, NOW))
    assert "kapatılacaktı ama uygulanmadı" in explanation["summary"]
    assert "manuel müdahale" in explanation["summary"]
