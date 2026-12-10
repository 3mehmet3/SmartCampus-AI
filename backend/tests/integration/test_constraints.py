"""Database constraints from architecture.md §5.3, verified against real PostgreSQL."""

from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Classroom, Device, OccupancyPeriod, Sensor, SensorReading

NOW = datetime(2026, 11, 18, 12, 0, 0, tzinfo=UTC)


async def _make_classroom(db_session, code="T-901") -> Classroom:
    classroom = Classroom(code=code, name="Test sınıfı", capacity=10)
    db_session.add(classroom)
    await db_session.flush()
    return classroom


async def test_invalid_device_type_rejected(db_session):
    classroom = await _make_classroom(db_session)
    db_session.add(
        Device(
            classroom_id=classroom.id,
            code="T901-HEAT-1",
            name="Isıtıcı",
            device_type="heater",
            rated_power_w=50,
        )
    )
    with pytest.raises(IntegrityError, match="ck_devices_device_type_valid"):
        await db_session.flush()


async def test_fan_device_accepted(db_session):
    classroom = await _make_classroom(db_session)
    db_session.add(
        Device(
            classroom_id=classroom.id,
            code="T901-FAN-1",
            name="Vantilatör",
            device_type="fan",
            rated_power_w=1.8,
        )
    )
    await db_session.flush()


async def test_mode_sensor_accepted(db_session):
    classroom = await _make_classroom(db_session)
    db_session.add(
        Sensor(classroom_id=classroom.id, code="T901-MODE-1", sensor_type="mode", unit="bool")
    )
    await db_session.flush()


async def test_duplicate_reading_rejected(db_session):
    classroom = await _make_classroom(db_session)
    sensor = Sensor(
        classroom_id=classroom.id, code="T901-TEMP-1", sensor_type="temperature", unit="C"
    )
    db_session.add(sensor)
    await db_session.flush()

    db_session.add(SensorReading(sensor_id=sensor.id, measured_at=NOW, value=21.5))
    await db_session.flush()
    db_session.add(SensorReading(sensor_id=sensor.id, measured_at=NOW, value=21.5))
    with pytest.raises(IntegrityError, match="uq_reading"):
        await db_session.flush()


async def test_second_open_occupancy_period_rejected(db_session):
    classroom = await _make_classroom(db_session)
    db_session.add(OccupancyPeriod(classroom_id=classroom.id, state="occupied", started_at=NOW))
    await db_session.flush()
    db_session.add(OccupancyPeriod(classroom_id=classroom.id, state="vacant", started_at=NOW))
    with pytest.raises(IntegrityError, match="uq_occupancy_open"):
        await db_session.flush()
