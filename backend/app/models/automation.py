"""automation_rules, automation_decisions and rule_changes tables."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AutomationRule(Base):
    __tablename__ = "automation_rules"
    __table_args__ = (
        CheckConstraint("target_type IN ('light', 'fan', 'ac', 'any')", name="target_type_valid"),
        # Smaller number wins conflicts
        CheckConstraint("priority BETWEEN 1 AND 100", name="priority_range"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    target_type: Mapped[str] = mapped_column(String(16))
    priority: Mapped[int] = mapped_column(SmallInteger)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))


class AutomationDecision(Base):
    __tablename__ = "automation_decisions"
    __table_args__ = (
        CheckConstraint(
            "action IN ('turn_on', 'turn_off', 'set_setpoint', 'keep_on', 'keep_off')",
            name="action_valid",
        ),
        CheckConstraint(
            "suppressed_by IN ('override_active', 'min_toggle_interval', 'stale_data',"
            " 'automation_disabled')",
            name="suppressed_by_valid",
        ),
        # An executed action cannot also be suppressed
        CheckConstraint("NOT executed OR suppressed_by IS NULL", name="executed_not_suppressed"),
        Index("ix_decisions_classroom_time", "classroom_id", text("evaluated_at DESC")),
        Index("ix_decisions_device_time", "device_id", text("evaluated_at DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    classroom_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("classrooms.id"))
    device_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("devices.id"))
    rule_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("automation_rules.id"))
    evaluated_at: Mapped[datetime]
    action: Mapped[str] = mapped_column(String(16))
    previous_state: Mapped[str | None] = mapped_column(String(8))
    target_state: Mapped[str | None] = mapped_column(String(8))
    executed: Mapped[bool]
    suppressed_by: Mapped[str | None] = mapped_column(String(32))
    reason_code: Mapped[str] = mapped_column(String(48))
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB)
    rule_params: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    engine_version: Mapped[str] = mapped_column(String(16))


class RuleChange(Base):
    __tablename__ = "rule_changes"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    rule_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("automation_rules.id"))
    old_params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    new_params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    suggestion: Mapped[dict[str, Any]] = mapped_column(JSONB)
    llm_interaction_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("llm_interactions.id")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    approved_at: Mapped[datetime | None]
    rejected_at: Mapped[datetime | None]
    reverted_at: Mapped[datetime | None]
