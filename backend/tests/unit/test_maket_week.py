import re
from datetime import UTC, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from app.services.maket import COMMANDS
from app.services.maket_week import DERS, MAKET_EPOCH, last_day, maket_lectures, week_start
from smartcore.campus import load_campus

FIRMWARE = (
    Path(__file__).resolve().parents[3] / "firmware" / "Akilli_Bina_YZ" / "Akilli_Bina_YZ.ino"
)
TZ = "Europe/Istanbul"
IST = ZoneInfo(TZ)


def test_ders_matches_firmware():
    source = FIRMWARE.read_text(encoding="utf-8")
    table = re.search(r"DERS\[ODA\]\[GUN_SAYISI\] = \{(.*?)\n\};", source, re.S).group(1)
    rows = [tuple(re.findall(r'"([01]{8})"', line)) for line in table.splitlines()]
    rows = [r for r in rows if r]
    # firmware room order: amfi, koridor, sinif, lab
    assert rows == [DERS["AMFI"], DERS["KORIDOR"], DERS["SINIF"], DERS["LAB"]]


def test_maket_lectures_merge_consecutive_hours():
    monday = [(lec.start, lec.end) for lec in maket_lectures("AMFI") if lec.day_of_week == 1]
    assert monday == [(time(8), time(10)), (time(12), time(14))]
    friday_lab = [(lec.start, lec.end) for lec in maket_lectures("LAB") if lec.day_of_week == 5]
    assert friday_lab == [(time(10), time(14))]
    assert [len(maket_lectures(r)) for r in ("AMFI", "KORIDOR", "SINIF", "LAB")] == [7, 0, 8, 6]
    assert maket_lectures("YOK") == []


def test_week_start_without_readings_is_the_epoch():
    start = week_start(None, TZ)
    assert start == datetime(2027, 1, 4, 8, tzinfo=IST)
    assert start.date() == MAKET_EPOCH


def test_week_start_is_the_next_monday_after_the_latest_reading():
    assert week_start(datetime(2026, 12, 16, 10, tzinfo=UTC), TZ).date() == MAKET_EPOCH
    wednesday = datetime(2027, 1, 6, 15, tzinfo=IST)
    assert week_start(wednesday, TZ) == datetime(2027, 1, 11, 8, tzinfo=IST)
    sunday_night = datetime(2027, 1, 10, 23, 30, tzinfo=IST)
    assert week_start(sunday_night, TZ).date().isoformat() == "2027-01-11"
    monday_morning = datetime(2027, 1, 11, 7, tzinfo=IST)
    assert week_start(monday_morning, TZ).date().isoformat() == "2027-01-18"


def test_firmware_codes_match_campus():
    source = FIRMWARE.read_text(encoding="utf-8")
    campus = load_campus()
    devices = re.search(r"cihazKod\[N\] = \{(.*?)\};", source, re.S).group(1)
    assert sorted(re.findall(r'"([A-Z]+-[A-Z]+-1)"', devices)) == sorted(
        d.code for room in campus.rooms for d in room.devices
    )
    rooms = re.findall(r'"([A-Z]+)"', re.search(r"ODA_KOD\[ODA\] = \{(.*?)\};", source).group(1))
    kinds = set(re.findall(r'okumaEkle\(j, [^,]+, "([A-Z]+)"', source))
    sensors = {s.code for room in campus.rooms for s in room.sensors}
    assert kinds == {"PIR", "LUX", "TEMP", "MODE"}
    assert {f"{r}-{k}-1" for r in rooms for k in kinds} == sensors


def test_last_day_is_the_weekday_of_the_latest_maket_reading():
    assert last_day(None, TZ) == 0
    assert last_day(datetime(2027, 1, 6, 15, tzinfo=IST), TZ) == 2
    assert last_day(datetime(2027, 1, 8, 13, 0, tzinfo=UTC), TZ) == 4
    assert last_day(datetime(2027, 1, 9, 10, tzinfo=IST), TZ) == 4


def test_firmware_day_commands_match_backend():
    source = FIRMWARE.read_text(encoding="utf-8")
    panel = set(re.findall(r'data-c="(gun[0-9])"', source))
    assert panel == {c for c in COMMANDS if c.startswith("gun")} == {f"gun{d}" for d in range(5)}
    assert "const int GUN_SAYISI = 5" in source
