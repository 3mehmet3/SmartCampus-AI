"""Live metrics from device_state_history and the maket-day comparison (F3-05)."""

import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Classroom, Device, DeviceStateHistory, SensorReading
from app.services.automation import TIMEZONE, load_rules, rule_config
from app.services.maket_week import day_start, last_day
from simulator import maket
from smartcore.campus import load_campus
from smartcore.metrics import compute_metrics
from smartcore.types import ComparisonReport, DeviceSpec, MetricsReport, StepRecord

STEP_S = 10
_comparison_cache: dict[tuple, ComparisonReport] = {}
_week_cache: dict[tuple, maket.WeekResult] = {}


async def latest_time(session: AsyncSession) -> datetime | None:
    return await session.scalar(select(func.max(SensorReading.measured_at)))


async def live_metrics(
    session: AsyncSession, start: datetime | None, end: datetime | None
) -> MetricsReport:
    """Desired-state history sampled every STEP_S; no ground truth, so people is None."""
    tz = ZoneInfo(load_campus().timezone)
    end = end or await latest_time(session) or datetime.now(UTC)
    start = start or end.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    devices = list(await session.scalars(select(Device)))
    rooms = {
        c.id: c.code for c in await session.scalars(select(Classroom).order_by(Classroom.code))
    }
    history = list(
        await session.scalars(
            select(DeviceStateHistory)
            .where(DeviceStateHistory.kind == "desired", DeviceStateHistory.changed_at < end)
            .order_by(DeviceStateHistory.changed_at, DeviceStateHistory.id)
        )
    )
    changes: dict[int, list[DeviceStateHistory]] = {d.id: [] for d in devices}
    for h in history:
        changes[h.device_id].append(h)

    steps = []
    t = start
    while t < end:
        for room_id, room_code in rooms.items():
            states = {
                d.code: _state_at(changes[d.id], t) for d in devices if d.classroom_id == room_id
            }
            if states:
                steps.append(StepRecord(t, room_code, states, None))
        t += timedelta(seconds=STEP_S)

    specs = {d.code: DeviceSpec(d.code, d.device_type, float(d.rated_power_w)) for d in devices}
    rules = await load_rules(session)
    return compute_metrics(
        steps,
        specs,
        STEP_S,
        {
            "source": "live",
            "mode": "smart",
            "scenario": None,
            "seed": None,
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "rule_versions": {r.code: r.version for r in rules},
        },
    )


def _state_at(changes: list[DeviceStateHistory], at: datetime) -> str:
    state = "off"
    for h in changes:
        if h.changed_at > at:
            break
        state = h.state
    return state


async def maket_day(session: AsyncSession) -> int:
    """The school day of the latest reading on the maket's calendar (Backend control)."""
    latest = await session.scalar(
        select(func.max(SensorReading.measured_at)).where(
            SensorReading.measured_at >= day_start(0, TIMEZONE)
        )
    )
    return last_day(latest, TIMEZONE)


async def comparison(session: AsyncSession) -> ComparisonReport:
    """Last maket day: firmware Klasik, campus.json rules, current database rules."""
    current = [rule_config(r) for r in await load_rules(session)]
    day = await maket_day(session)
    key = (tuple((r.code, r.version) for r in current), day)
    if key not in _comparison_cache:
        _comparison_cache[key] = await asyncio.to_thread(
            maket.comparison, load_campus().rules, current, None, (day,)
        )
    return _comparison_cache[key]


async def maket_week(session: AsyncSession, day: int) -> maket.WeekResult:
    """One maket day with the current database rules (suggestion context)."""
    current = [rule_config(r) for r in await load_rules(session)]
    key = (tuple((r.code, r.version) for r in current), day)
    if key not in _week_cache:
        _week_cache[key] = await asyncio.to_thread(maket.run_week, current, None, (day,))
    return _week_cache[key]
