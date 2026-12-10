"""Room snapshot from the database, engine run and decision logging (F3-03, F3-04)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AutomationDecision,
    AutomationRule,
    Classroom,
    Device,
    DeviceStateHistory,
    ManualOverride,
    OccupancyPeriod,
    Schedule,
    Sensor,
    SensorReading,
)
from smartcore.campus import in_lecture, load_campus
from smartcore.engine import ENGINE_VERSION, evaluate
from smartcore.occupancy import next_occupancy
from smartcore.params import occupancy_params
from smartcore.types import (
    Decision,
    DeviceSnapshot,
    Lecture,
    Mode,
    MotionSample,
    OccupancyStatus,
    RoomSnapshot,
    RuleConfig,
)

TIMEZONE = load_campus().timezone


async def load_rules(session: AsyncSession) -> list[AutomationRule]:
    return list(await session.scalars(select(AutomationRule).order_by(AutomationRule.priority)))


def rule_config(rule: AutomationRule) -> RuleConfig:
    return RuleConfig(rule.code, rule.priority, rule.enabled, rule.version, dict(rule.params))


async def run_room(
    session: AsyncSession, classroom: Classroom, now: datetime
) -> list[AutomationDecision]:
    """Evaluate one room at `now` and write occupancy, decisions and desired states; no commit."""
    rules = await load_rules(session)
    configs = [rule_config(r) for r in rules]
    r01 = next(c for c in configs if c.code == "R01")
    sensors = {
        s.sensor_type: s
        for s in await session.scalars(select(Sensor).where(Sensor.classroom_id == classroom.id))
    }
    devices = list(
        await session.scalars(
            select(Device).where(Device.classroom_id == classroom.id).order_by(Device.code)
        )
    )
    lecture = in_lecture(await lectures_on(session, classroom, now), now, TIMEZONE)

    open_period = await session.scalar(
        select(OccupancyPeriod).where(
            OccupancyPeriod.classroom_id == classroom.id, OccupancyPeriod.ended_at.is_(None)
        )
    )
    prev = OccupancyStatus(
        open_period.state if open_period else "unknown",
        open_period.started_at if open_period else now,
        None,
        None,
    )
    pir = sensors.get("motion")
    occupancy = next_occupancy(
        prev,
        await _motion_samples(session, pir, now) if pir else [],
        now,
        lecture,
        occupancy_params(r01, classroom.code, pir.stale_after_s if pir else 120),
    )
    if open_period is None or open_period.state != occupancy.state:
        if open_period is not None:
            open_period.ended_at = now
            await session.flush()
        session.add(
            OccupancyPeriod(classroom_id=classroom.id, state=occupancy.state, started_at=now)
        )

    snapshot = RoomSnapshot(
        room_code=classroom.code,
        now=now,
        mode=await room_mode(session, sensors.get("mode"), now),
        in_lecture=lecture,
        occupancy=occupancy,
        lux=await fresh_value(session, sensors.get("light"), now),
        temperature_c=await fresh_value(session, sensors.get("temperature"), now),
        devices=tuple(
            [
                DeviceSnapshot(
                    d.code,
                    d.device_type,
                    d.desired_state,
                    d.last_state_change_at,
                    await _override_state(session, d, now),
                )
                for d in devices
            ]
        ),
    )

    by_code = {d.code: d for d in devices}
    rule_ids = {r.code: r.id for r in rules}
    rows = []
    for decision in evaluate(snapshot, configs):
        device = by_code[decision.device_code]
        if not decision.executed and await _same_as_last(session, device, decision):
            continue
        target = "on" if decision.action == "turn_on" else "off"
        row = AutomationDecision(
            classroom_id=classroom.id,
            device_id=device.id,
            rule_id=rule_ids[decision.rule_code],
            evaluated_at=now,
            action=decision.action,
            previous_state=device.desired_state,
            target_state=target,
            executed=decision.executed,
            suppressed_by=decision.suppressed_by,
            reason_code=decision.rule_code,
            inputs=dict(decision.inputs),
            rule_params=dict(decision.params),
            engine_version=ENGINE_VERSION,
        )
        session.add(row)
        await session.flush()
        if decision.executed:
            device.desired_state = target
            device.last_state_change_at = now
            device.updated_at = now
            session.add(
                DeviceStateHistory(
                    device_id=device.id,
                    kind="desired",
                    state=target,
                    changed_at=now,
                    source="automation",
                    decision_id=row.id,
                )
            )
        rows.append(row)
    await session.flush()
    return rows


async def lectures_on(session: AsyncSession, classroom: Classroom, now: datetime) -> list[Lecture]:
    day = now.astimezone(ZoneInfo(TIMEZONE)).date()
    schedules = await session.scalars(
        select(Schedule).where(
            Schedule.classroom_id == classroom.id,
            Schedule.valid_from <= day,
            Schedule.valid_to >= day,
        )
    )
    return [Lecture(s.day_of_week, s.start_time, s.end_time, s.course_code) for s in schedules]


async def _motion_samples(
    session: AsyncSession, pir: Sensor, now: datetime
) -> list[MotionSample]:
    base = select(SensorReading).where(
        SensorReading.sensor_id == pir.id, SensorReading.measured_at <= now
    )
    order = SensorReading.measured_at.desc()
    latest = await session.scalar(base.order_by(order).limit(1))
    motion = await session.scalar(base.where(SensorReading.value >= 0.5).order_by(order).limit(1))
    return [MotionSample(r.measured_at, r.value >= 0.5) for r in (latest, motion) if r]


async def latest_reading(
    session: AsyncSession, sensor: Sensor, now: datetime
) -> SensorReading | None:
    return await session.scalar(
        select(SensorReading)
        .where(SensorReading.sensor_id == sensor.id, SensorReading.measured_at <= now)
        .order_by(SensorReading.measured_at.desc())
        .limit(1)
    )


async def fresh_value(session: AsyncSession, sensor: Sensor | None, now: datetime) -> float | None:
    reading = await latest_reading(session, sensor, now) if sensor else None
    if reading is None or now - reading.measured_at > timedelta(seconds=sensor.stale_after_s):
        return None
    return reading.value


async def room_mode(session: AsyncSession, sensor: Sensor | None, now: datetime) -> Mode:
    reading = await latest_reading(session, sensor, now) if sensor else None
    return "manual" if reading is not None and reading.value < 0.5 else "smart"


async def _override_state(session: AsyncSession, device: Device, now: datetime) -> str | None:
    override = await session.scalar(
        select(ManualOverride)
        .where(
            ManualOverride.device_id == device.id,
            ManualOverride.cancelled_at.is_(None),
            ManualOverride.starts_at <= now,
            ManualOverride.expires_at > now,
        )
        .order_by(ManualOverride.starts_at.desc())
        .limit(1)
    )
    return override.state if override else None


async def _same_as_last(session: AsyncSession, device: Device, decision: Decision) -> bool:
    last = await session.scalar(
        select(AutomationDecision)
        .where(AutomationDecision.device_id == device.id)
        .order_by(AutomationDecision.evaluated_at.desc(), AutomationDecision.id.desc())
        .limit(1)
    )
    return (
        last is not None
        and not last.executed
        and (last.action, last.suppressed_by) == (decision.action, decision.suppressed_by)
    )
