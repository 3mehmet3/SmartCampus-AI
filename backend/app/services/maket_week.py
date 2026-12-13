"""The maket's simulated school week (firmware DERS table) mapped onto calendar weeks."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from smartcore.types import Lecture

# Copy of DERS in firmware/Akilli_Bina_YZ/Akilli_Bina_YZ.ino: one character per hour from 08:00,
# Monday to Friday; tests/unit/test_maket_week.py keeps the two equal.
DERS = {
    "AMFI": ("11001100", "00111100", "11000011", "00110000", "11110000"),
    "KORIDOR": ("00000000", "00000000", "00000000", "00000000", "00000000"),
    "SINIF": ("11110011", "11001111", "00111100", "11111100", "00110011"),
    "LAB": ("00111100", "11000011", "11110000", "00001111", "00111100"),
}
FIRST_HOUR = 8
COURSE_CODE = "MAKET"
# Calendar weeks from this Monday on belong to the maket; campus.json lectures end the day before.
MAKET_EPOCH = date(2027, 1, 4)


def maket_lectures(room_code: str) -> list[Lecture]:
    lectures = []
    for day, hours in enumerate(DERS.get(room_code, ())):
        start = None
        for h, bit in enumerate(hours + "0"):
            if bit == "1" and start is None:
                start = h
            elif bit != "1" and start is not None:
                lectures.append(
                    Lecture(
                        day + 1,
                        time(FIRST_HOUR + start),
                        time(FIRST_HOUR + h),
                        COURSE_CODE,
                    )
                )
                start = None
    return lectures


def week_start(latest_reading: datetime | None, tz: str) -> datetime:
    """Monday 08:00 local of the first maket week that starts after every stored reading."""
    zone = ZoneInfo(tz)
    day = MAKET_EPOCH
    if latest_reading is not None:
        day = max(day, latest_reading.astimezone(zone).date() + timedelta(days=1))
    day += timedelta(days=(7 - day.weekday()) % 7)
    return datetime.combine(day, time(FIRST_HOUR), zone)
