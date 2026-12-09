import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from simulator.manual import load_chart, states_at
from simulator.scenario import load_scenario
from smartcore.campus import load_campus

TZ = "Europe/Istanbul"
SCENARIOS = Path(__file__).resolve().parents[2] / "simulator" / "scenarios"
DAY = date(2026, 12, 16)


@pytest.fixture
def chart(tmp_path):
    path = tmp_path / "chart.json"
    path.write_text(
        json.dumps(
            {
                "name": "mini",
                "presses": [
                    {"at": "10:00", "device": "AMFI-LED-1", "state": "off"},
                    {"at": "09:00", "device": "AMFI-LED-1", "state": "on"},
                    {"at": "09:30", "device": "AMFI-FAN-1", "state": "on"},
                ],
            }
        ),
        encoding="utf-8",
    )
    return load_chart(path, DAY, TZ)


def utc(hour: int, minute: int) -> datetime:
    return datetime(2026, 12, 16, hour - 3, minute, tzinfo=UTC)


def test_chart_presses_sorted_on_scenario_day(chart):
    assert [p.at for p in chart.presses] == [utc(9, 0), utc(9, 30), utc(10, 0)]
    assert chart.placeholder is False


def test_playback_applies_presses_up_to_now(chart):
    devices = ["AMFI-LED-1", "AMFI-FAN-1"]
    assert states_at(chart, devices, utc(8, 59)) == {"AMFI-LED-1": "off", "AMFI-FAN-1": "off"}
    assert states_at(chart, devices, utc(9, 0)) == {"AMFI-LED-1": "on", "AMFI-FAN-1": "off"}
    assert states_at(chart, devices, utc(9, 45)) == {"AMFI-LED-1": "on", "AMFI-FAN-1": "on"}
    assert states_at(chart, devices, utc(10, 0)) == {"AMFI-LED-1": "off", "AMFI-FAN-1": "on"}


def test_demo_manual_chart_is_placeholder_for_campus_devices():
    campus = load_campus()
    demo = load_scenario(SCENARIOS / "demo.json", campus.timezone)
    chart = load_chart(SCENARIOS / "demo.manual.json", DAY, campus.timezone)
    codes = {d.code for r in campus.rooms for d in r.devices}
    assert chart.placeholder is True
    assert {p.device_code for p in chart.presses} == codes
    assert all(demo.start <= p.at <= demo.end for p in chart.presses)
