"""schedules table (architecture.md §5.3)."""

from datetime import date, time

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Schedule(Base):
    __tablename__ = "schedules"
    __table_args__ = (
        # ISO day of week, 1 = Monday
        CheckConstraint("day_of_week BETWEEN 1 AND 7", name="day_of_week_iso"),
        CheckConstraint("expected_attendance >= 0", name="attendance_nonnegative"),
        CheckConstraint("end_time > start_time", name="time_range_ordered"),
        CheckConstraint("valid_to >= valid_from", name="valid_range_ordered"),
        Index("ix_schedules_lookup", "classroom_id", "day_of_week", "start_time"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    classroom_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("classrooms.id", ondelete="CASCADE")
    )
    course_code: Mapped[str] = mapped_column(String(32))
    title: Mapped[str | None] = mapped_column(String(150))
    day_of_week: Mapped[int] = mapped_column(SmallInteger)
    start_time: Mapped[time]
    end_time: Mapped[time]
    valid_from: Mapped[date]
    valid_to: Mapped[date]
    expected_attendance: Mapped[int | None] = mapped_column(SmallInteger)
