from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from smartcore.types import Campus, Lecture


def load_campus(path: Path | None = None) -> Campus:
    raise NotImplementedError


def in_lecture(lectures: Sequence[Lecture], now: datetime, tz: str) -> bool:
    raise NotImplementedError
