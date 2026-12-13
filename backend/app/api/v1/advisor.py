"""AI endpoints: explain, suggestions and rule changes (F3-06, plan §2.5)."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from advisor.client import LLMClient
from app.api.deps import SessionDep
from app.services import advisor
from smartcore.types import StaleChange

router = APIRouter()
ClientDep = Annotated[LLMClient, Depends(advisor.get_llm_client)]


class ManualChange(BaseModel):
    rule_code: str
    room_code: str | None = None
    param: str
    value: float


@router.post("/llm/explain/{decision_id}")
async def explain(decision_id: int, session: SessionDep, client: ClientDep) -> dict[str, Any]:
    try:
        result = await advisor.explain_decision(session, decision_id, client)
    except advisor.NotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    await session.commit()
    return result


@router.post("/llm/suggestions")
async def suggestions(session: SessionDep, client: ClientDep) -> dict[str, Any]:
    result = await advisor.suggest_changes(session, client)
    await session.commit()
    return result


@router.get("/rule-changes")
async def rule_changes(
    session: SessionDep,
    status_: Annotated[Literal["pending", "approved", "all"], Query(alias="status")] = "pending",
) -> list[dict[str, Any]]:
    return await advisor.list_changes(session, status_)


@router.post("/rule-changes", status_code=status.HTTP_201_CREATED)
async def create_change(body: ManualChange, session: SessionDep) -> dict[str, Any]:
    try:
        result = await advisor.manual_change(
            session, body.rule_code, body.room_code, body.param, body.value
        )
    except advisor.NotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except advisor.Invalid as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    await session.commit()
    return result


@router.post("/rule-changes/{change_id}/{verb}")
async def decide(
    change_id: int, verb: Literal["approve", "reject", "revert"], session: SessionDep
) -> dict[str, Any]:
    try:
        result = await advisor.decide(session, change_id, verb)
    except advisor.NotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except StaleChange as exc:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    await session.commit()
    return result
