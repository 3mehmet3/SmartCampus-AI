"""GET /maket: live state of the physical maket, read from its ESP32."""

from functools import lru_cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.services.maket import MaketBridge

router = APIRouter()


@lru_cache
def get_bridge() -> MaketBridge:
    return MaketBridge(get_settings().esp32_url)


BridgeDep = Annotated[MaketBridge, Depends(get_bridge)]


@router.get("/maket")
async def maket(bridge: BridgeDep) -> dict[str, Any]:
    return await bridge.snapshot()
