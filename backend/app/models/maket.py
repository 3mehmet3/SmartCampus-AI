"""maket_samples table: every successful GET /veri read from the maket's ESP32 (V21)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Double, Identity, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class MaketSample(Base):
    __tablename__ = "maket_samples"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    fetched_at: Mapped[datetime] = mapped_column(index=True)
    mode: Mapped[str] = mapped_column(Text)
    control: Mapped[str | None] = mapped_column(Text)
    environment: Mapped[str | None] = mapped_column(Text)
    running: Mapped[bool]
    sim_day: Mapped[int | None] = mapped_column(Integer)
    sim_minute: Mapped[int | None] = mapped_column(Integer)
    power_w: Mapped[float | None] = mapped_column(Double)
    voltage_v: Mapped[float | None] = mapped_column(Double)
    current_ma: Mapped[float | None] = mapped_column(Double)
    # The whole /veri answer as received; its format is not yet checked against the firmware.
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB)
