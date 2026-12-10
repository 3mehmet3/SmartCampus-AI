from datetime import UTC, datetime, timedelta

from smartcore.metrics import compare, compute_metrics
from smartcore.types import DeviceSpec, MetricsMeta, StepRecord

T0 = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)
STEP_S = 60
DEVICES = {
    "AMFI-LED-1": DeviceSpec("AMFI-LED-1", "light", 2.35),
    "AMFI-FAN-1": DeviceSpec("AMFI-FAN-1", "fan", 1.8),
    "KORIDOR-LED-1": DeviceSpec("KORIDOR-LED-1", "light", 2.35),
}
META: MetricsMeta = {
    "source": "simulation",
    "mode": "smart",
    "scenario": "mini",
    "seed": 42,
    "period_start": T0.isoformat(),
    "period_end": (T0 + timedelta(hours=1)).isoformat(),
    "rule_versions": {"R01": 1, "R05": 1, "R06": 1, "R07": 1},
}


def steps(room, rows):
    """rows: (people, {device: state}) per step, one step apart."""
    return [
        StepRecord(T0 + timedelta(seconds=i * STEP_S), room, states, people)
        for i, (people, states) in enumerate(rows)
    ]


def metrics(records):
    return compute_metrics(records, DEVICES, STEP_S, META)


def test_energy_wh_from_rated_power():
    report = metrics(
        steps("AMFI", [(1, {"AMFI-LED-1": "on", "AMFI-FAN-1": "on"})] * 60)
        + steps("KORIDOR", [(0, {"KORIDOR-LED-1": "on"})] * 20)
    )
    assert report["rooms"]["AMFI"]["energy_wh_estimated"] == 4.15
    assert report["rooms"]["KORIDOR"]["energy_wh_estimated"] == 0.78
    assert report["total"]["energy_wh_estimated"] == 4.93
    assert report["schema_version"] == 1
    assert report["mode"] == "smart"
    assert report["step_s"] == STEP_S


def test_vacant_on_minutes():
    report = metrics(
        steps(
            "AMFI",
            [(0, {"AMFI-LED-1": "on", "AMFI-FAN-1": "on"})] * 3
            + [(0, {"AMFI-LED-1": "on", "AMFI-FAN-1": "off"})] * 2
            + [(5, {"AMFI-LED-1": "on", "AMFI-FAN-1": "on"})] * 4,
        )
    )
    assert report["rooms"]["AMFI"]["vacant_on_minutes"] == 8.0


def test_false_off_counts_off_with_people():
    report = metrics(
        steps(
            "AMFI",
            [
                (3, {"AMFI-LED-1": "on", "AMFI-FAN-1": "on"}),
                (3, {"AMFI-LED-1": "off", "AMFI-FAN-1": "on"}),
                (3, {"AMFI-LED-1": "on", "AMFI-FAN-1": "on"}),
                (0, {"AMFI-LED-1": "off", "AMFI-FAN-1": "off"}),
                (2, {"AMFI-LED-1": "off", "AMFI-FAN-1": "off"}),
            ],
        )
    )
    assert report["rooms"]["AMFI"]["false_off_count"] == 1
    assert report["total"]["false_off_count"] == 1


def test_false_off_is_none_without_ground_truth():
    report = metrics(
        steps("AMFI", [(None, {"AMFI-LED-1": "on"}), (None, {"AMFI-LED-1": "off"})])
        + steps("KORIDOR", [(0, {"KORIDOR-LED-1": "on"})])
    )
    assert report["rooms"]["AMFI"]["false_off_count"] is None
    assert report["rooms"]["KORIDOR"]["false_off_count"] == 0
    assert report["total"]["false_off_count"] is None


def test_toggle_count():
    led = ["on", "on", "off", "on", "off", "off"]
    report = metrics(steps("AMFI", [(1, {"AMFI-LED-1": s}) for s in led]))
    assert report["rooms"]["AMFI"]["toggle_count"] == 3


def test_steps_are_ordered_by_time():
    records = steps("AMFI", [(1, {"AMFI-LED-1": s}) for s in ["off", "on", "on"]])
    assert metrics(reversed(records)) == metrics(records)


def test_savings_formula():
    manual = metrics(steps("AMFI", [(1, {"AMFI-FAN-1": "on"})] * 60))
    smart = metrics(
        steps("AMFI", [(1, {"AMFI-FAN-1": "on"})] * 45 + [(0, {"AMFI-FAN-1": "off"})] * 15)
    )
    report = compare(manual, [("Akıllı (önce)", smart)])

    assert report["source"] == "simulation"
    assert report["scenario"] == "mini"
    assert report["seed"] == 42
    base, col = report["columns"]
    assert base["label"] == "Manuel"
    assert base["savings_pct"] is None
    assert col["label"] == "Akıllı (önce)"
    assert col["savings_pct"] == 25.0


def test_savings_is_none_when_manual_uses_no_energy():
    idle = metrics(steps("AMFI", [(0, {"AMFI-LED-1": "off"})] * 5))
    assert compare(idle, [("Akıllı", idle)])["columns"][1]["savings_pct"] is None
