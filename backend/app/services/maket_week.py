"""The maket's simulated school week (firmware DERS table) mapped onto calendar weeks."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from simulator.maket import (
    COURSE_CODE,
    DAY_NAMES,
    DAYS,
    DERS,
    FIRST_HOUR,
    MAKET_EPOCH,
    day_start,
    maket_lectures,
)

__all__ = [
    "COURSE_CODE",
    "DAY_NAMES",
    "DERS",
    "FIRST_HOUR",
    "MAKET_EPOCH",
    "day_start",
    "last_day",
    "maket_lectures",
    "week_start",
]


def week_start(latest_reading: datetime | None, tz: str) -> datetime:
    """Monday 08:00 local of the first maket week that starts after every stored reading."""
    zone = ZoneInfo(tz)
    day = MAKET_EPOCH
    if latest_reading is not None:
        day = max(day, latest_reading.astimezone(zone).date() + timedelta(days=1))
    day += timedelta(days=(7 - day.weekday()) % 7)
    return datetime.combine(day, time(FIRST_HOUR), zone)


def last_day(latest_maket_reading: datetime | None, tz: str) -> int:
    """School day (0 = Monday) the maket last ran; Monday before any run."""
    if latest_maket_reading is None:
        return 0
    return min(latest_maket_reading.astimezone(ZoneInfo(tz)).weekday(), DAYS - 1)
