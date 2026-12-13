"""Seed data from smartcore/campus.json: rooms, devices, sensors, lectures and rules.

Idempotent: every row is looked up first, so running the script twice creates
nothing new. Run with:  python -m scripts.seed
"""

import asyncio
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.models import AutomationRule, Classroom, Device, Schedule, Sensor
from app.services.maket_week import MAKET_EPOCH, maket_lectures
from smartcore.campus import load_campus
from smartcore.types import Campus

DEVICE_NAMES = {"light": "LED", "fan": "fan"}
RULE_NAMES = {
    "R01": ("Boş sınıfta ışıkları kapat", "light"),
    "R05": ("Dolu sınıfta ışık (hysteresis)", "light"),
    "R06": ("Dolu odada fan (hysteresis)", "fan"),
    "R07": ("Ders dışı saatlerde tüm cihazları kapat", "any"),
}
# campus.json lectures repeat every week until the maket's simulated weeks begin
VALID_FROM, VALID_TO = date(2000, 1, 1), MAKET_EPOCH - timedelta(days=1)
MAKET_VALID_TO = date(2099, 12, 31)


async def get_or_create(session: AsyncSession, model: type, code: str, values: dict[str, Any]):
    row = await session.scalar(select(model).where(model.code == code))
    if row is None:
        row = model(code=code, **values)
        session.add(row)
        await session.flush()
        return row, True
    return row, False


async def seed(session: AsyncSession, campus: Campus | None = None) -> dict[str, int]:
    campus = campus or load_campus()
    created = {"classrooms": 0, "devices": 0, "sensors": 0, "schedules": 0, "rules": 0}
    r06 = next(r for r in campus.rules if r.code == "R06")

    for room in campus.rooms:
        classroom, new = await get_or_create(session, Classroom, room.code, {"name": room.name})
        created["classrooms"] += new

        for d in room.devices:
            values = {
                "classroom_id": classroom.id,
                "name": f"{room.name} {DEVICE_NAMES[d.device_type]}",
                "device_type": d.device_type,
                "rated_power_w": d.rated_power_w,
                # informational: the engine reads R06's param (plan §1 #11)
                "min_toggle_interval_s": (
                    r06.params["min_toggle_interval_s"] if d.device_type == "fan" else 0
                ),
            }
            _, new = await get_or_create(session, Device, d.code, values)
            created["devices"] += new

        for sensor in room.sensors:
            values = {
                "classroom_id": classroom.id,
                "sensor_type": sensor.sensor_type,
                "unit": sensor.unit,
                "stale_after_s": sensor.stale_after_s,
            }
            _, new = await get_or_create(session, Sensor, sensor.code, values)
            created["sensors"] += new

        lectures = [(lec, VALID_FROM, VALID_TO) for lec in room.lectures]
        lectures += [(lec, MAKET_EPOCH, MAKET_VALID_TO) for lec in maket_lectures(room.code)]
        for lec, valid_from, valid_to in lectures:
            key = {
                "classroom_id": classroom.id,
                "course_code": lec.course_code,
                "day_of_week": lec.day_of_week,
                "start_time": lec.start,
            }
            row = await session.scalar(select(Schedule).filter_by(**key))
            if row is None:
                session.add(
                    Schedule(**key, end_time=lec.end, valid_from=valid_from, valid_to=valid_to)
                )
                await session.flush()
                created["schedules"] += 1
            else:
                row.valid_to = valid_to

    for rule in campus.rules:
        name, target_type = RULE_NAMES[rule.code]
        values = {
            "name": name,
            "target_type": target_type,
            "priority": rule.priority,
            "enabled": rule.enabled,
            "params": dict(rule.params),
            "version": rule.version,
        }
        _, new = await get_or_create(session, AutomationRule, rule.code, values)
        created["rules"] += new

    return created


async def main() -> None:
    engine = create_async_engine(get_settings().database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        created = await seed(session)
        await session.commit()
    await engine.dispose()
    print(f"Seed done. Created: {created}")


if __name__ == "__main__":
    asyncio.run(main())
