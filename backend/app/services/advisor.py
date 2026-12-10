"""LLM explanations and suggestions with llm_interactions logging, rule_changes rows (F3-06)."""

from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from advisor.client import LLMClient, OpenRouterClient
from advisor.service import explain, suggest
from app.core.config import get_settings
from app.models import AutomationDecision, AutomationRule, Classroom, Device, LLMInteraction
from app.models import RuleChange as RuleChangeRow
from app.services.automation import load_rules, rule_config
from app.services.metrics import demo_smart_report
from simulator.context import suggestion_context
from smartcore import rule_changes
from smartcore.types import DecisionRecord, LLMCallRecord, RuleChange


@lru_cache
def get_llm_client() -> LLMClient:
    """One client per process, so its cache and daily budget span requests."""
    s = get_settings()
    key = s.openrouter_api_key.get_secret_value() if s.openrouter_api_key else None
    return OpenRouterClient(
        api_key=key,
        model=s.llm_model,
        fallback_models=s.fallback_models,
        timeout_s=s.llm_timeout_seconds,
        daily_budget=s.llm_daily_request_budget,
        today=lambda: datetime.now(UTC).date(),
    )


class NotFound(Exception):
    pass


async def explain_decision(
    session: AsyncSession, decision_id: int, client: LLMClient
) -> dict[str, Any]:
    row = await session.execute(
        select(AutomationDecision, Classroom.code, Device.code, AutomationRule.code)
        .join(Classroom, AutomationDecision.classroom_id == Classroom.id)
        .join(Device, AutomationDecision.device_id == Device.id)
        .join(AutomationRule, AutomationDecision.rule_id == AutomationRule.id)
        .where(AutomationDecision.id == decision_id)
    )
    found = row.first()
    if found is None:
        raise NotFound(f"decision {decision_id} not found")
    d, room, device, rule = found
    record: DecisionRecord = {
        "decision_id": d.id,
        "room_code": room,
        "device_code": device,
        "action": d.action,
        "rule_code": rule,
        "executed": d.executed,
        "suppressed_by": d.suppressed_by,
        "evaluated_at": d.evaluated_at.isoformat(),
        "params": d.rule_params or {},
        "inputs": d.inputs,
    }
    result = await explain(record, client)
    response_json = dict(result["explanation"]) if result["output_source"] == "llm" else None
    interaction = await _log(
        session, result["call"], response_json, classroom_id=d.classroom_id, decision_id=d.id
    )
    return {
        "decision_id": d.id,
        "output_source": result["output_source"],
        "model": result["call"]["used_model"],
        "explanation": result["explanation"],
        "cached": result["call"]["cached"],
        "interaction_id": interaction.id,
    }


async def suggest_changes(session: AsyncSession, client: LLMClient) -> dict[str, Any]:
    rules = await load_rules(session)
    configs = {r.code: rule_config(r) for r in rules}
    ctx = suggestion_context(await demo_smart_report(session), configs)
    result = await suggest(ctx, configs, client)
    response_json = {"suggestions": result["accepted"]} if result["status"] == "ok" else None
    interaction = await _log(session, result["call"], response_json)

    ids = {r.code: r.id for r in rules}
    created = []
    for s in result["accepted"]:
        change = rule_changes.propose(configs[s["rule_code"]], s, 0)
        row = RuleChangeRow(
            rule_id=ids[change.rule_code],
            old_params=dict(change.old_params),
            new_params=dict(change.new_params),
            suggestion=dict(s),
            llm_interaction_id=interaction.id,
        )
        session.add(row)
        await session.flush()
        created.append({"id": row.id, "suggestion": s})
    return {
        "status": result["status"],
        "message": result["message"],
        "rule_changes": created,
        "rejected": result["rejected"],
        "interaction_id": interaction.id,
    }


def change_status(row: RuleChangeRow) -> str:
    if row.rejected_at is not None:
        return "rejected"
    return "approved" if row.approved_at is not None else "pending"


async def list_changes(session: AsyncSession, status: str) -> list[dict[str, Any]]:
    rows = await session.execute(
        select(RuleChangeRow, AutomationRule.code)
        .join(AutomationRule, RuleChangeRow.rule_id == AutomationRule.id)
        .order_by(RuleChangeRow.id.desc())
    )
    return [
        {
            "id": row.id,
            "rule_code": code,
            "status": change_status(row),
            "suggestion": row.suggestion,
            "approved_at": row.approved_at.isoformat() if row.approved_at else None,
            "reverted_at": row.reverted_at.isoformat() if row.reverted_at else None,
        }
        for row, code in rows
        if status == "all" or change_status(row) == status
    ]


async def decide(session: AsyncSession, change_id: int, verb: str) -> dict[str, Any]:
    """approve, reject or revert through smartcore.rule_changes; StaleChange propagates."""
    row = await session.get(RuleChangeRow, change_id, with_for_update=True)
    if row is None:
        raise NotFound(f"rule change {change_id} not found")
    rule = await session.get(AutomationRule, row.rule_id, with_for_update=True)
    change = RuleChange(
        id=row.id,
        rule_code=rule.code,
        old_params=row.old_params,
        new_params=row.new_params,
        suggestion=row.suggestion,
        approved_at=row.approved_at,
        rejected_at=row.rejected_at,
        reverted_at=row.reverted_at,
    )
    now = datetime.now(UTC)
    if verb == "reject":
        change = rule_changes.reject(change, now)
    else:
        apply = rule_changes.approve if verb == "approve" else rule_changes.revert
        config, change = apply(rule_config(rule), change, now)
        rule.params = dict(config.params)
        rule.version = config.version
        rule.updated_at = now
    row.approved_at, row.rejected_at, row.reverted_at = (
        change.approved_at,
        change.rejected_at,
        change.reverted_at,
    )
    await session.flush()
    return {
        "id": row.id,
        "status": change_status(row),
        "rule_code": rule.code,
        "version": rule.version,
        "params": rule.params,
    }


async def _log(
    session: AsyncSession,
    call: LLMCallRecord,
    response_json: dict[str, Any] | None,
    classroom_id: int | None = None,
    decision_id: int | None = None,
) -> LLMInteraction:
    tokens = (call["prompt_tokens"], call["completion_tokens"])
    row = LLMInteraction(
        capability=call["capability"],
        triggered_by="user",
        classroom_id=classroom_id,
        decision_id=decision_id,
        requested_model=call["requested_model"],
        used_model=call["used_model"],
        prompt_version=call["prompt_version"],
        context=call["context"],
        context_hash=call["context_hash"],
        response_text=call["response_text"],
        response_json=response_json,
        output_source=call["output_source"],
        status=call["status"],
        error_message=call["error_message"],
        prompt_tokens=call["prompt_tokens"],
        completion_tokens=call["completion_tokens"],
        total_tokens=sum(tokens) if None not in tokens else None,
        latency_ms=call["latency_ms"],
    )
    session.add(row)
    await session.flush()
    return row
