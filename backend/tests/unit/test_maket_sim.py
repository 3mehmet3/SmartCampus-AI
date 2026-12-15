import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from simulator import maket
from smartcore.campus import load_campus
from smartcore.menu import apply_value

FIRMWARE = (
    Path(__file__).resolve().parents[3] / "firmware" / "Akilli_Bina_YZ" / "Akilli_Bina_YZ.ino"
)
CAMPUS = load_campus()
RULES = {r.code: r for r in CAMPUS.rules}
IST = ZoneInfo(CAMPUS.timezone)


def _floats(source: str, name: str) -> tuple[float, ...]:
    body = re.search(rf"const float {name}\[[A-Z_]+\]\s*=\s*\{{(.*?)\}};", source).group(1)
    return tuple(float(x) for x in body.split(","))


def test_weather_tables_match_firmware():
    source = FIRMWARE.read_text(encoding="utf-8")
    assert _floats(source, "BULUT") == maket.BULUT
    assert _floats(source, "SICAK_TABAN") == maket.SICAK_TABAN
    assert _floats(source, "CEPHE") == maket.CEPHE


def test_world_matches_firmware_week():
    # Totals of the firmware's own dunyaDolu/dunyaHareket over the week, compiled from the .ino
    week = [(r, d, m) for r in range(4) for d in range(5) for m in range(maket.DAY_MIN)]
    assert sum(maket.occupied(*x) for x in week) == 4247
    assert sum(maket.motion(*x) for x in week) == 2352


def test_world_follows_the_lecture_table():
    amfi, koridor = maket.ROOM_INDEX["AMFI"], maket.ROOM_INDEX["KORIDOR"]
    assert all(maket.occupied(amfi, 0, m) for m in range(120))  # Monday 08-10 lecture
    assert maket.occupied(koridor, 0, 120)  # break after a lecture hour
    assert not any(
        maket.motion(r, d, m) and not maket.occupied(r, d, m)
        for r in range(4)
        for d in range(5)
        for m in range(0, maket.DAY_MIN, 7)
    )


def test_reading_is_daylight_lux_and_rounded_temperature():
    world = maket.MaketWorld(CAMPUS.timezone)
    at = datetime(2027, 1, 6, 12, 0, tzinfo=IST)  # Wednesday, minute 240
    reading = world.read("SINIF", at, light_on=True)
    assert reading.lux == round(maket.daylight(2, 2, 240) * 1000, 1)
    assert reading.temperature_c == round(maket.temperature(2, 240, True), 1)
    assert world.people("SINIF", at) == 1


def test_week_runs_with_maket_lectures_and_is_repeatable():
    first = maket.run_week(CAMPUS.rules)
    assert first.report == maket.run_week(CAMPUS.rules).report
    assert first.report["scenario"] == "maket"
    assert len(first.steps) == 5 * maket.DAY_MIN * len(CAMPUS.rooms)
    assert first.report["total"]["false_off_count"] == 2
    lecture_inputs = [
        td.decision.inputs["in_lecture"]
        for td in first.decisions
        if td.decision.room_code == "AMFI"
    ]
    assert True in lecture_inputs


def test_classic_week_never_switches_off_with_people_inside():
    report = maket.classic_week()
    assert report["total"]["false_off_count"] == 0
    assert report["total"]["vacant_on_minutes"] > 1000


def test_comparison_columns():
    report = maket.comparison(CAMPUS.rules, CAMPUS.rules)
    labels = [c["label"] for c in report["columns"]]
    assert labels == [maket.CLASSIC, maket.INITIAL, maket.CURRENT]
    assert report["columns"][1]["savings_pct"] > 0
    assert report["columns"][1] == {**report["columns"][2], "label": maket.INITIAL}


def test_measured_change_on_the_maket_week():
    r05 = dict(RULES["R05"].params)
    better = maket.measure_change(
        CAMPUS.rules, "R05", r05, apply_value(r05, None, "lux_off_above", 600)
    )
    assert (better["scenario"], better["verdict"]) == ("maket", "better")
    assert better["after"]["false_off_count"] < better["before"]["false_off_count"]

    r01 = dict(RULES["R01"].params)
    worse = maket.measure_change(
        CAMPUS.rules, "R01", r01, apply_value(r01, None, "lecture_vacancy_timeout_min", 10)
    )
    assert worse["verdict"] == "worse"


def test_diagnosis_names_the_rule_behind_each_false_off():
    week = maket.run_week(load_campus().rules)
    d = maket.diagnosis(week)
    causes = {(c["room_code"], c["rule_code"]): c["count"] for c in d["false_off_causes"]}
    assert causes == {("AMFI", "R05"): 1, ("LAB", "R05"): 1}
    assert sum(causes.values()) == week.report["total"]["false_off_count"]
    closed = {(c["room_code"], c["rule_code"]) for c in d["empty_room_closed_by"]}
    assert ("KORIDOR", "R01") in closed and ("AMFI", "R07") in closed


def test_one_day_is_that_day_of_the_week():
    days = [maket.run_week(CAMPUS.rules, days=(d,)).report for d in maket.ALL_DAYS]
    week = maket.run_week(CAMPUS.rules).report["total"]
    assert round(sum(d["total"]["energy_wh_estimated"] for d in days), 2) == pytest.approx(
        week["energy_wh_estimated"]
    )
    assert [d["total"]["false_off_count"] for d in days] == [0, 0, 2, 0, 0]
    assert days[2]["period_start"] == "2027-01-06T05:00:00+00:00"
    assert days[2]["period_end"] == "2027-01-06T13:00:00+00:00"


def test_measured_change_on_one_day():
    r05 = dict(RULES["R05"].params)
    new = apply_value(r05, None, "lux_off_above", 600)
    assert maket.measure_change(CAMPUS.rules, "R05", r05, new, days=(2,))["verdict"] == "better"
    assert maket.measure_change(CAMPUS.rules, "R05", r05, new, days=(0,))["verdict"] == "neutral"
