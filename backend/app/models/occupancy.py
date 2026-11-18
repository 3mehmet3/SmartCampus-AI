"""occupancy_periods table (architecture.md §5.3)."""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class OccupancyPeriod(Base):
    __tablename__ = "occupancy_periods"
    __table_args__ = (
        CheckConstraint("state IN ('occupied', 'vacant', 'unknown')", name="state_valid"),
        CheckConstraint("ended_at IS NULL OR ended_at > started_at", name="period_ordered"),
        # At most one open period (ended_at IS NULL) per classroom
        Index(
            "uq_occupancy_open",
            "classroom_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
        Index("ix_occupancy_time", "classroom_id", text("started_at DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    classroom_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("classrooms.id", ondelete="CASCADE")
    )
    state: Mapped[str] = mapped_column(String(10))
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
