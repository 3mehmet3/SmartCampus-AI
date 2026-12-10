"""Store a reading packet and run the engine for the rooms in it (F3-03)."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Classroom, Device, Sensor, SensorReading
from app.services.automation import run_room


@dataclass(frozen=True)
class Reading:
    sensor_code: str
    measured_at: datetime
    value: float


@dataclass
class IngestResult:
    accepted: int = 0
    duplicates: int = 0
    rejected: list[dict[str, Any]] = field(default_factory=list)
    desired_state: dict[str, str] = field(default_factory=dict)


async def ingest(session: AsyncSession, readings: Sequence[Reading]) -> IngestResult:
    """Insert readings (duplicates ignored, unknown sensors rejected per row); no commit."""
    codes = {r.sensor_code for r in readings}
    sensors = {
        s.code: s for s in await session.scalars(select(Sensor).where(Sensor.code.in_(codes)))
    }
    result = IngestResult()
    now_by_room: dict[int, datetime] = {}
    for index, r in enumerate(readings):
        sensor = sensors.get(r.sensor_code)
        if sensor is None:
            result.rejected.append(
                {"index": index, "sensor_code": r.sensor_code, "reason": "unknown_sensor"}
            )
            continue
        inserted = await session.scalar(
            insert(SensorReading)
            .values(sensor_id=sensor.id, measured_at=r.measured_at, value=r.value)
            .on_conflict_do_nothing(constraint="uq_reading")
            .returning(SensorReading.id)
        )
        if inserted is None:
            result.duplicates += 1
        else:
            result.accepted += 1
        room = sensor.classroom_id
        now_by_room[room] = max(now_by_room.get(room, r.measured_at), r.measured_at)

    for classroom_id, now in now_by_room.items():
        await run_room(session, await session.get(Classroom, classroom_id), now)
    devices = await session.scalars(
        select(Device).where(Device.classroom_id.in_(now_by_room)).order_by(Device.code)
    )
    result.desired_state = {d.code: d.desired_state for d in devices}
    return result
