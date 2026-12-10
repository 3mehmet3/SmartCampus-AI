"""POST /ingest/readings: the architecture.md §6.3 contract (F3-03)."""

import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import AwareDatetime, BaseModel

from app.api.deps import SessionDep
from app.core.config import get_settings
from app.services.ingest import Reading, ingest

router = APIRouter()


class ReadingIn(BaseModel):
    sensor_code: str
    measured_at: AwareDatetime
    value: float


class ReadingsIn(BaseModel):
    source: str
    readings: list[ReadingIn]


@router.post("/ingest/readings", status_code=status.HTTP_202_ACCEPTED)
async def ingest_readings(
    body: ReadingsIn,
    session: SessionDep,
    x_device_key: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    expected = get_settings().ingest_api_key.get_secret_value()
    if x_device_key is None or not secrets.compare_digest(x_device_key.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or missing X-Device-Key")
    result = await ingest(
        session, [Reading(r.sensor_code, r.measured_at, r.value) for r in body.readings]
    )
    await session.commit()
    return {
        "accepted": result.accepted,
        "duplicates": result.duplicates,
        "rejected": result.rejected,
        "desired_state": result.desired_state,
    }
