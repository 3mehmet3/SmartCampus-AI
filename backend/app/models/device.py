"""devices, manual_overrides and device_state_history tables (architecture.md §5.3)."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint(
            "device_type IN ('light', 'fan', 'ac', 'projector', 'other')", name="device_type_valid"
        ),
        CheckConstraint("rated_power_w >= 0", name="rated_power_nonnegative"),
        CheckConstraint("min_toggle_interval_s >= 0", name="min_toggle_nonnegative"),
        CheckConstraint("desired_state IN ('on', 'off')", name="desired_state_valid"),
        CheckConstraint("reported_state IN ('on', 'off', 'unknown')", name="reported_state_valid"),
        # Only an AC has a temperature setpoint
        CheckConstraint(
            "device_type = 'ac' OR desired_setpoint_c IS NULL", name="setpoint_only_for_ac"
        ),
        Index("ix_devices_classroom", "classroom_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    classroom_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("classrooms.id", ondelete="RESTRICT")
    )
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    device_type: Mapped[str] = mapped_column(String(16))
    rated_power_w: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    automation_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    min_toggle_interval_s: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    desired_state: Mapped[str] = mapped_column(String(8), server_default=text("'off'"))
    desired_setpoint_c: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    reported_state: Mapped[str | None] = mapped_column(String(8))
    reported_at: Mapped[datetime | None]
    last_state_change_at: Mapped[datetime | None]
    is_simulated: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))


class ManualOverride(Base):
    __tablename__ = "manual_overrides"
    __table_args__ = (
        CheckConstraint("state IN ('on', 'off')", name="state_valid"),
        CheckConstraint("expires_at > starts_at", name="expires_after_start"),
        # Fast "is there an active override?" lookup; cancelled rows drop out
        Index(
            "ix_overrides_active",
            "device_id",
            "expires_at",
            postgresql_where=text("cancelled_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    device_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("devices.id", ondelete="CASCADE"))
    state: Mapped[str] = mapped_column(String(8))
    setpoint_c: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    reason: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[str] = mapped_column(String(64))
    starts_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    expires_at: Mapped[datetime]
    cancelled_at: Mapped[datetime | None]


class DeviceStateHistory(Base):
    __tablename__ = "device_state_history"
    __table_args__ = (
        CheckConstraint("kind IN ('desired', 'reported')", name="kind_valid"),
        CheckConstraint("state IN ('on', 'off', 'unknown')", name="state_valid"),
        CheckConstraint(
            "source IN ('automation', 'override', 'manual_api', 'device', 'system')",
            name="source_valid",
        ),
        Index("ix_dsh_device_time", "device_id", "kind", text("changed_at DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    device_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("devices.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(10))
    state: Mapped[str] = mapped_column(String(8))
    setpoint_c: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    changed_at: Mapped[datetime]
    source: Mapped[str] = mapped_column(String(16))
    decision_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("automation_decisions.id")
    )
    override_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("manual_overrides.id"))
