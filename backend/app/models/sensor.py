"""sensors and sensor_readings tables (architecture.md §5.3)."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Double,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Sensor(Base):
    __tablename__ = "sensors"
    __table_args__ = (
        CheckConstraint(
            "sensor_type IN ('motion', 'temperature', 'light', 'humidity', 'power', 'mode')",
            name="sensor_type_valid",
        ),
        CheckConstraint("stale_after_s > 0", name="stale_after_positive"),
        # device_id only links a power sensor to the device it measures
        CheckConstraint("sensor_type = 'power' OR device_id IS NULL", name="device_only_for_power"),
        CheckConstraint(
            "min_valid IS NULL OR max_valid IS NULL OR min_valid < max_valid",
            name="valid_range_ordered",
        ),
        Index("ix_sensors_classroom", "classroom_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    classroom_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("classrooms.id", ondelete="RESTRICT")
    )
    device_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("devices.id", ondelete="SET NULL")
    )
    code: Mapped[str] = mapped_column(String(64), unique=True)
    sensor_type: Mapped[str] = mapped_column(String(16))
    unit: Mapped[str] = mapped_column(String(16))
    min_valid: Mapped[float | None] = mapped_column(Double)
    max_valid: Mapped[float | None] = mapped_column(Double)
    stale_after_s: Mapped[int] = mapped_column(Integer, server_default=text("120"))
    is_simulated: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    last_value: Mapped[float | None] = mapped_column(Double)
    last_seen_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))


class SensorReading(Base):
    __tablename__ = "sensor_readings"
    __table_args__ = (
        CheckConstraint("quality IN ('ok', 'out_of_range', 'suspect')", name="quality_valid"),
        # Idempotent ingestion: a re-sent packet is a silent no-op
        UniqueConstraint("sensor_id", "measured_at", name="uq_reading"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    sensor_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sensors.id", ondelete="RESTRICT")
    )
    measured_at: Mapped[datetime]
    received_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    value: Mapped[float] = mapped_column(Double)
    quality: Mapped[str] = mapped_column(String(16), server_default=text("'ok'"))
