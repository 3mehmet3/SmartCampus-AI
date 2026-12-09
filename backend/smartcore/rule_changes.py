from dataclasses import replace
from datetime import datetime

from smartcore.menu import apply_value
from smartcore.types import RuleChange, RuleConfig, StaleChange, Suggestion

__all__ = ["RuleChange", "StaleChange", "approve", "propose", "reject", "revert"]


def propose(rule: RuleConfig, s: Suggestion, change_id: int) -> RuleChange:
    if s["rule_code"] != rule.code:
        raise ValueError(f"suggestion is for {s['rule_code']}, not {rule.code}")
    new_params = apply_value(rule.params, s["room_code"], s["param"], s["proposed_value"])
    return RuleChange(
        id=change_id,
        rule_code=rule.code,
        old_params=dict(rule.params),
        new_params=new_params,
        suggestion=s,
    )


def approve(rule: RuleConfig, c: RuleChange, now: datetime) -> tuple[RuleConfig, RuleChange]:
    _require_pending(c)
    if dict(rule.params) != dict(c.old_params):
        raise StaleChange(f"rule {rule.code} changed since change {c.id} was proposed")
    return (
        replace(rule, params=dict(c.new_params), version=rule.version + 1),
        replace(c, approved_at=now),
    )


def reject(c: RuleChange, now: datetime) -> RuleChange:
    _require_pending(c)
    return replace(c, rejected_at=now)


def revert(rule: RuleConfig, c: RuleChange, now: datetime) -> tuple[RuleConfig, RuleChange]:
    if c.approved_at is None or c.reverted_at is not None:
        raise StaleChange(f"change {c.id} is not an applied change")
    if dict(rule.params) != dict(c.new_params):
        raise StaleChange(f"rule {rule.code} changed after change {c.id}; only the last reverts")
    return (
        replace(rule, params=dict(c.old_params), version=rule.version + 1),
        replace(c, reverted_at=now),
    )


def _require_pending(c: RuleChange) -> None:
    if c.approved_at is not None or c.rejected_at is not None:
        raise StaleChange(f"change {c.id} is already decided")
