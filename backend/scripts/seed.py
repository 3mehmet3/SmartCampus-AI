"""Seed data: 3 classrooms with devices and sensors, plus the initial rule set.

Idempotent: every row is looked up by its unique code first, so running the
script twice creates nothing new. Run with:  python -m scripts.seed
"""

import asyncio
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.models import AutomationRule, Classroom, Device, Sensor

# Power ratings and capacities are sample assumptions for the report (README).
CLASSROOMS = [
    {"code": "B-201", "name": "Bilgisayar Lab 1", "building": "B Blok", "floor": 2, "capacity": 30},
    {"code": "B-202", "name": "Bilgisayar Lab 2", "building": "B Blok", "floor": 2, "capacity": 24},
    {"code": "B-203", "name": "Derslik B-203", "building": "B Blok", "floor": 2, "capacity": 40},
]

# Per classroom: one light, one AC (architecture.md §11 seed scope)
DEVICE_TEMPLATES = [
    {
        "suffix": "LIGHT-1",
        "name": "LED aydınlatma",
        "device_type": "light",
        "rated_power_w": 120,
        "min_toggle_interval_s": 0,
    },
    {
        "suffix": "AC-1",
        "name": "Klima",
        "device_type": "ac",
        "rated_power_w": 1200,
        "min_toggle_interval_s": 180,
    },
]

SENSOR_TEMPLATES = [
    {
        "suffix": "PIR-1",
        "sensor_type": "motion",
        "unit": "bool",
        "min_valid": 0.0,
        "max_valid": 1.0,
        "stale_after_s": 120,
    },
    {
        "suffix": "TEMP-1",
        "sensor_type": "temperature",
        "unit": "C",
        "min_valid": -10.0,
        "max_valid": 50.0,
        "stale_after_s": 180,
    },
    {
        "suffix": "LUX-1",
        "sensor_type": "light",
        "unit": "lux",
        "min_valid": 0.0,
        "max_valid": 20000.0,
        "stale_after_s": 180,
    },
]

# Initial rule set with the example parameters from architecture.md §7.4.
# Priority encodes §7.3 layers: energy rules (40s) win over comfort rules (50s).
RULES = [
    {
        "code": "R01_VACANT_LIGHTS_OFF",
        "name": "Boş sınıfta ışıkları kapat",
        "target_type": "light",
        "priority": 40,
        "params": {"vacancy_timeout_min": 10},
    },
    {
        "code": "R02_VACANT_AC_OFF",
        "name": "Boş sınıfta klimayı kapat",
        "target_type": "ac",
        "priority": 41,
        "params": {"vacancy_timeout_min": 10},
    },
    {
        "code": "R03_SCHEDULED_NO_SHOW",
        "name": "Ders planlı ama sınıf boş: cihazları kapalı tut",
        "target_type": "any",
        "priority": 42,
        "params": {"no_show_grace_min": 15},
    },
    {
        "code": "R05_OCCUPIED_LIGHTS",
        "name": "Dolu sınıfta ışık (hysteresis)",
        "target_type": "light",
        "priority": 50,
        "params": {"lux_on_below": 300, "lux_off_above": 500},
    },
    {
        "code": "R06_OCCUPIED_AC_COMFORT",
        "name": "Dolu sınıfta klima konforu (hysteresis)",
        "target_type": "ac",
        "priority": 51,
        "params": {"on_above_c": 26, "off_below_c": 23},
    },
    {
        "code": "R07_AFTER_HOURS_OFF",
        "name": "Ders dışı saatlerde tüm cihazları kapat",
        "target_type": "any",
        "priority": 45,
        "params": {"vacancy_timeout_min": 5},
    },
]


def device_code(classroom_code: str, suffix: str) -> str:
    return f"{classroom_code.replace('-', '')}-{suffix}"  # 'B-201' -> 'B201-AC-1'


async def get_or_create(session: AsyncSession, model: type, code: str, values: dict[str, Any]):
    row = await session.scalar(select(model).where(model.code == code))
    if row is None:
        row = model(code=code, **values)
        session.add(row)
        await session.flush()
        return row, True
    return row, False


async def seed(session: AsyncSession) -> dict[str, int]:
    created = {"classrooms": 0, "devices": 0, "sensors": 0, "rules": 0}

    for c in CLASSROOMS:
        classroom, new = await get_or_create(
            session, Classroom, c["code"], {k: v for k, v in c.items() if k != "code"}
        )
        created["classrooms"] += new

        for d in DEVICE_TEMPLATES:
            values = {k: v for k, v in d.items() if k != "suffix"}
            values["classroom_id"] = classroom.id
            _, new = await get_or_create(
                session, Device, device_code(c["code"], d["suffix"]), values
            )
            created["devices"] += new

        for s in SENSOR_TEMPLATES:
            values = {k: v for k, v in s.items() if k != "suffix"}
            values["classroom_id"] = classroom.id
            _, new = await get_or_create(
                session, Sensor, device_code(c["code"], s["suffix"]), values
            )
            created["sensors"] += new

    for r in RULES:
        _, new = await get_or_create(
            session, AutomationRule, r["code"], {k: v for k, v in r.items() if k != "code"}
        )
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
