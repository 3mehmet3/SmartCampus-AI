import re
from datetime import UTC, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from app.services.maket_week import DERS, MAKET_EPOCH, maket_lectures, week_start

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
