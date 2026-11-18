"""llm_interactions table (architecture.md §5.3)."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class LLMInteraction(Base):
    __tablename__ = "llm_interactions"
    __table_args__ = (
        CheckConstraint(
            "capability IN ('decision_explanation', 'energy_analysis', 'recommendation')",
            name="capability_valid",
        ),
        CheckConstraint("triggered_by IN ('user', 'scheduled')", name="triggered_by_valid"),
        CheckConstraint("output_source IN ('llm', 'template', 'none')", name="output_source_valid"),
        CheckConstraint(
            "status IN ('success', 'validation_failed', 'timeout', 'rate_limited',"
            " 'http_error', 'budget_exceeded', 'disabled')",
            name="status_valid",
        ),
        Index("ix_llm_capability_time", "capability", text("created_at DESC")),
        Index("ix_llm_decision", "decision_id"),
        # Cache lookup: same context hash, previously successful answer
        Index("ix_llm_cache", "context_hash", postgresql_where=text("status = 'success'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    capability: Mapped[str] = mapped_column(String(24))
    triggered_by: Mapped[str] = mapped_column(String(12))
    classroom_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("classrooms.id"))
    decision_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("automation_decisions.id")
    )
    period_start: Mapped[datetime | None]
    period_end: Mapped[datetime | None]
    requested_model: Mapped[str] = mapped_column(String(128))
    used_model: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str] = mapped_column(String(16))
    context: Mapped[dict[str, Any]] = mapped_column(JSONB)
    context_hash: Mapped[str] = mapped_column(CHAR(64))
    response_text: Mapped[str | None] = mapped_column(Text)
    response_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    output_source: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20))
    error_message: Mapped[str | None] = mapped_column(Text)
    provider_request_id: Mapped[str | None] = mapped_column(String(128))
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    total_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
