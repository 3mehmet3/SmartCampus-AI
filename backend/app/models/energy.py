"""energy_consumption table (architecture.md §5.3)."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class EnergyConsumption(Base):
    __tablename__ = "energy_consumption"
    __table_args__ = (
        CheckConstraint("energy_wh >= 0", name="energy_nonnegative"),
        # Hourly bucket
        CheckConstraint("on_seconds BETWEEN 0 AND 3600", name="on_seconds_in_hour"),
        CheckConstraint("period_end > period_start", name="period_ordered"),
        # A measured row must point to the power sensor it came from
        CheckConstraint(
            "source = 'estimated' OR sensor_id IS NOT NULL", name="measured_has_sensor"
        ),
        UniqueConstraint("device_id", "period_start", "source", name="uq_energy_bucket"),
        Index("ix_energy_period", "period_start"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    device_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("devices.id", ondelete="CASCADE"))
    period_start: Mapped[datetime]
    period_end: Mapped[datetime]
    energy_wh: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    on_seconds: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(10))
    method: Mapped[str] = mapped_column(String(32))
    sensor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sensors.id"))
    computed_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
