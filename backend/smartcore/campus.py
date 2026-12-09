import json
from collections.abc import Sequence
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from smartcore.types import Campus, DeviceSpec, Lecture, RoomSpec, RuleConfig, SensorSpec

DEFAULT_PATH = Path(__file__).with_name("campus.json")


def load_campus(path: Path | None = None) -> Campus:
    data = json.loads((path or DEFAULT_PATH).read_text(encoding="utf-8"))
    rooms = tuple(
        RoomSpec(
            code=r["code"],
            name=r["name"],
            devices=tuple(DeviceSpec(**d) for d in r["devices"]),
            sensors=tuple(SensorSpec(**s) for s in r["sensors"]),
            lectures=tuple(
                Lecture(
                    day_of_week=lec["day_of_week"],
                    start=time.fromisoformat(lec["start"]),
                    end=time.fromisoformat(lec["end"]),
                    course_code=lec["course_code"],
                )
                for lec in r["lectures"]
            ),
        )
        for r in data["rooms"]
    )
    rules = tuple(
        RuleConfig(
            code=r["code"],
            priority=r["priority"],
            enabled=r["enabled"],
            version=r.get("version", 1),
            params=r["params"],
        )
        for r in data["rules"]
    )
    return Campus(timezone=data["timezone"], rooms=rooms, rules=rules)


def in_lecture(lectures: Sequence[Lecture], now: datetime, tz: str) -> bool:
    local = now.astimezone(ZoneInfo(tz))
    wall = local.time()
    return any(
        lec.day_of_week == local.isoweekday() and lec.start <= wall < lec.end for lec in lectures
    )
