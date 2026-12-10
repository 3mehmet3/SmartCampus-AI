"""Read APIs for the dashboard: rooms, decisions, metrics, comparison (F3-05, plan §2.5)."""

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import AwareDatetime
from sqlalchemy import select

from app.api.deps import SessionDep
from app.models import (
    AutomationDecision,
    AutomationRule,
    Classroom,
    Device,
    OccupancyPeriod,
    Sensor,
    SensorReading,
)
from app.services.automation import TIMEZONE, fresh_value, lectures_on, room_mode
from app.services.metrics import comparison, live_metrics
from smartcore.campus import in_lecture
from smartcore.types import ComparisonReport, MetricsReport

router = APIRouter()


@router.get("/rooms")
async def rooms(session: SessionDep) -> list[dict[str, Any]]:
    out = []
    for room in await session.scalars(select(Classroom).order_by(Classroom.id)):
        sensors = {
            s.sensor_type: s
            for s in await session.scalars(select(Sensor).where(Sensor.classroom_id == room.id))
        }
        now = await session.scalar(
            select(SensorReading.measured_at)
            .join(Sensor)
            .where(Sensor.classroom_id == room.id)
            .order_by(SensorReading.measured_at.desc())
            .limit(1)
        ) or datetime.now(UTC)
        period = await session.scalar(
            select(OccupancyPeriod).where(
                OccupancyPeriod.classroom_id == room.id, OccupancyPeriod.ended_at.is_(None)
            )
        )
        devices = await session.scalars(
            select(Device).where(Device.classroom_id == room.id).order_by(Device.code)
        )
        out.append(
            {
                "room_code": room.code,
                "name": room.name,
                "mode": await room_mode(session, sensors.get("mode"), now),
                "in_lecture": in_lecture(await lectures_on(session, room, now), now, TIMEZONE),
                "lux": await fresh_value(session, sensors.get("light"), now),
                "temperature_c": await fresh_value(session, sensors.get("temperature"), now),
                "occupancy": {
                    "state": period.state if period else "unknown",
                    "since": period.started_at.isoformat() if period else None,
                },
                "devices": [
                    {
                        "code": d.code,
                        "device_type": d.device_type,
                        "desired_state": d.desired_state,
                        "reported_state": d.reported_state,
                    }
                    for d in devices
                ],
            }
        )
    return out


@router.get("/decisions")
async def decisions(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=200)] = 20
) -> list[dict[str, Any]]:
    rows = await session.execute(
        select(AutomationDecision, Classroom.code, Device.code, AutomationRule.code)
        .join(Classroom, AutomationDecision.classroom_id == Classroom.id)
        .join(Device, AutomationDecision.device_id == Device.id)
        .join(AutomationRule, AutomationDecision.rule_id == AutomationRule.id)
        .order_by(AutomationDecision.evaluated_at.desc(), AutomationDecision.id.desc())
        .limit(limit)
    )
    return [
        {
            "id": d.id,
            "evaluated_at": d.evaluated_at.isoformat(),
            "room_code": room,
            "device_code": device,
            "action": d.action,
            "rule_code": rule,
            "executed": d.executed,
            "suppressed_by": d.suppressed_by,
        }
        for d, room, device, rule in rows
    ]


@router.get("/metrics")
async def metrics(
    session: SessionDep,
    start: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to")] = None,
) -> MetricsReport:
    return await live_metrics(session, start, end)


@router.get("/comparison")
async def get_comparison(session: SessionDep) -> ComparisonReport:
    return await comparison(session)
