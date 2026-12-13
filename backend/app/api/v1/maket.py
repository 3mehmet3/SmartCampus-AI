"""GET /maket: live state of the physical maket, read from its ESP32; power from maket_samples."""

from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.api.deps import SessionDep
from app.core.config import get_settings
from app.models import SensorReading
from app.services.automation import TIMEZONE
from app.services.maket import MAX_GAP_S, MaketBridge, energy_wh, power_history
from app.services.maket_week import week_start

router = APIRouter()

HISTORY_WINDOW = timedelta(minutes=30)


@lru_cache
def get_bridge() -> MaketBridge:
    return MaketBridge(get_settings().esp32_url)


BridgeDep = Annotated[MaketBridge, Depends(get_bridge)]


@router.get("/maket")
async def maket(bridge: BridgeDep, session: SessionDep) -> dict[str, Any]:
    result = await bridge.snapshot()
    if not result["connected"]:
        return result
    points = await power_history(session, datetime.now(UTC) - HISTORY_WINDOW)
    max_gap_s = max(MAX_GAP_S, 3 * get_settings().maket_poll_seconds)
    return {
        **result,
        "power_history": [[at.isoformat(), w] for at, w in points],
        "energy_wh": round(energy_wh(points, max_gap_s), 4),
    }


@router.get("/maket/week-start")
async def maket_week_start(session: SessionDep) -> dict[str, Any]:
    """Where the ESP32 puts its next simulated week (Backend control) on the calendar."""
    start = week_start(await session.scalar(select(func.max(SensorReading.measured_at))), TIMEZONE)
    return {"start": start.isoformat(), "start_epoch": int(start.timestamp())}
