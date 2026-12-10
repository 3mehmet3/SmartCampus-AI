"""Live metrics from device_state_history and the offline comparison (F3-05)."""

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Classroom, Device, DeviceStateHistory, SensorReading
from app.services.automation import load_rules, rule_config
from simulator.manual import load_chart
from simulator.offline import run
from simulator.scenario import load_scenario
from simulator.story import before_after
from smartcore.campus import load_campus
from smartcore.metrics import compute_metrics
from smartcore.types import ComparisonReport, DeviceSpec, MetricsReport, RuleConfig, StepRecord

STEP_S = 10
DEMO = Path(__file__).resolve().parents[2] / "simulator" / "scenarios" / "demo.json"
DEMO_SEED = 42
_comparison_cache: dict[tuple, ComparisonReport] = {}
_smart_cache: dict[tuple, MetricsReport] = {}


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


async def comparison(session: AsyncSession) -> ComparisonReport:
    """Demo scenario, seed 42: manual chart, campus.json rules, current database rules."""
    current = [rule_config(r) for r in await load_rules(session)]
    key = tuple((r.code, r.version) for r in current)
    if key not in _comparison_cache:
        _comparison_cache[key] = await asyncio.to_thread(_compare, current)
    return _comparison_cache[key]


async def demo_smart_report(session: AsyncSession) -> MetricsReport:
    """Demo scenario, seed 42, smart mode with the current database rules (suggestion context)."""
    current = [rule_config(r) for r in await load_rules(session)]
    key = tuple((r.code, r.version) for r in current)
    if key not in _smart_cache:
        _smart_cache[key] = await asyncio.to_thread(_smart, current)
    return _smart_cache[key]


def _smart(current: list[RuleConfig]) -> MetricsReport:
    campus = load_campus()
    scenario = load_scenario(DEMO, campus.timezone)
    return run(scenario, "smart", DEMO_SEED, campus=campus, rules=current).report


def _compare(current: list[RuleConfig]) -> ComparisonReport:
    campus = load_campus()
    scenario = load_scenario(DEMO, campus.timezone)
    day = scenario.start.astimezone(ZoneInfo(campus.timezone)).date()
    chart = load_chart(DEMO.with_name("demo.manual.json"), day, campus.timezone)
    report, _ = before_after(scenario, DEMO_SEED, chart, campus, campus.rules, current)
    return report
