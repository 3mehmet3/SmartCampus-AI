"""The maket's simulated school week (firmware DERS table) mapped onto calendar weeks."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from simulator.maket import COURSE_CODE, DERS, FIRST_HOUR, MAKET_EPOCH, maket_lectures

__all__ = ["COURSE_CODE", "DERS", "FIRST_HOUR", "MAKET_EPOCH", "maket_lectures", "week_start"]


def week_start(latest_reading: datetime | None, tz: str) -> datetime:
    """Monday 08:00 local of the first maket week that starts after every stored reading."""
    zone = ZoneInfo(tz)
    day = MAKET_EPOCH
    if latest_reading is not None:
        day = max(day, latest_reading.astimezone(zone).date() + timedelta(days=1))
    day += timedelta(days=(7 - day.weekday()) % 7)
    return datetime.combine(day, time(FIRST_HOUR), zone)
