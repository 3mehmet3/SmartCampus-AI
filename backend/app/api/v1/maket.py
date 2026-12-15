"""The physical maket: live state from its ESP32, power from maket_samples, commands (V23)."""

from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import SessionDep
from app.core.config import get_settings
from app.models import SensorReading
from app.services.automation import TIMEZONE
from app.services.maket import (
    MAX_GAP_S,
    Command,
    MaketBridge,
    MaketOffline,
    energy_wh,
    keep_finished,
    lost,
    power_history,
    stored_experiments,
)
from app.services.maket_week import DAY_NAMES, day_start, week_start
from app.services.metrics import maket_day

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
    experiments = result.get("experiments", [])
    if any(lost(e) for e in experiments):
        experiments = keep_finished(experiments, await stored_experiments(session))
    return {
        **result,
        "experiments": experiments,
        "power_history": [[at.isoformat(), w] for at, w in points],
        "energy_wh": round(energy_wh(points, max_gap_s), 4),
    }


class CommandBody(BaseModel):
    command: Command


@router.post("/maket/command")
async def maket_command(body: CommandBody, bridge: BridgeDep) -> dict[str, Any]:
    try:
        await bridge.command(body.command)
    except MaketOffline as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, f"Maket komutu iletilemedi: {exc}"
        ) from exc
    return {"ok": True, "command": body.command}


@router.get("/maket/week-start")
async def maket_week_start(session: SessionDep) -> dict[str, Any]:
    """Where the ESP32 puts its next simulated week (Backend control) on the calendar."""
    start = week_start(await session.scalar(select(func.max(SensorReading.measured_at))), TIMEZONE)
    return {"start": start.isoformat(), "start_epoch": int(start.timestamp())}


@router.get("/maket/day")
async def maket_last_day(session: SessionDep) -> dict[str, Any]:
    """The school day the maket last ran; suggestions, measurements and comparison use it."""
    day = await maket_day(session)
    start = day_start(day, TIMEZONE).astimezone(ZoneInfo(TIMEZONE))
    return {"day": day, "name": DAY_NAMES[day], "start": start.isoformat()}
