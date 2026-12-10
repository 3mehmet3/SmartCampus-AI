"""app.services.automation against real PostgreSQL: snapshot, engine and logging."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import Classroom, Device, DeviceStateHistory, OccupancyPeriod, Sensor, SensorReading
from app.services.automation import run_room
from scripts.seed import seed
from smartcore.engine import ENGINE_VERSION

# Thursday 2026-12-17 10:00 Istanbul: no lecture anywhere
T0 = datetime(2026, 12, 17, 7, 0, tzinfo=UTC)


async def _read(db_session, values: dict[str, float], at: datetime) -> None:
    for code, value in values.items():
        sensor_id = await db_session.scalar(select(Sensor.id).where(Sensor.code == code))
        db_session.add(SensorReading(sensor_id=sensor_id, measured_at=at, value=value))
    await db_session.flush()


async def test_motion_turns_light_on_and_logs_decision(db_session):
    await seed(db_session)
    amfi = await db_session.scalar(select(Classroom).where(Classroom.code == "AMFI"))
    await _read(db_session, {"AMFI-PIR-1": 1, "AMFI-LUX-1": 120, "AMFI-TEMP-1": 22}, T0)

    [row] = await run_room(db_session, amfi, T0)

    assert (row.action, row.reason_code, row.executed) == ("turn_on", "R05", True)
    assert row.engine_version == ENGINE_VERSION
    assert row.inputs["occupancy_state"] == "occupied"
    assert row.inputs["lux"] == 120
    assert row.rule_params["lux_on_below"] == 300
    led = await db_session.scalar(select(Device).where(Device.code == "AMFI-LED-1"))
    assert (led.desired_state, led.last_state_change_at) == ("on", T0)
    history = await db_session.scalar(
        select(DeviceStateHistory).where(DeviceStateHistory.decision_id == row.id)
    )
    assert (history.kind, history.state, history.source) == ("desired", "on", "automation")
    period = await db_session.scalar(
        select(OccupancyPeriod).where(OccupancyPeriod.classroom_id == amfi.id)
    )
    assert (period.state, period.started_at, period.ended_at) == ("occupied", T0, None)


async def test_vacancy_turns_light_off_and_closes_period(db_session):
    await seed(db_session)
    amfi = await db_session.scalar(select(Classroom).where(Classroom.code == "AMFI"))
    await _read(db_session, {"AMFI-PIR-1": 1, "AMFI-LUX-1": 120, "AMFI-TEMP-1": 22}, T0)
    await run_room(db_session, amfi, T0)

    later = T0 + timedelta(minutes=11)
    await _read(db_session, {"AMFI-PIR-1": 0, "AMFI-LUX-1": 420, "AMFI-TEMP-1": 22}, later)
    [row] = await run_room(db_session, amfi, later)

    assert (row.action, row.reason_code, row.previous_state) == ("turn_off", "R01", "on")
    periods = list(
        await db_session.scalars(
            select(OccupancyPeriod)
            .where(OccupancyPeriod.classroom_id == amfi.id)
            .order_by(OccupancyPeriod.started_at)
        )
    )
    assert [(p.state, p.ended_at) for p in periods] == [("occupied", later), ("vacant", None)]
    assert await run_room(db_session, amfi, later + timedelta(seconds=10)) == []
