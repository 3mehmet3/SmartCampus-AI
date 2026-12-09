from datetime import datetime

from smartcore.types import RuleChange, RuleConfig, StaleChange, Suggestion

__all__ = ["RuleChange", "StaleChange", "approve", "propose", "reject", "revert"]


def propose(rule: RuleConfig, s: Suggestion, change_id: int) -> RuleChange:
    raise NotImplementedError


def approve(rule: RuleConfig, c: RuleChange, now: datetime) -> tuple[RuleConfig, RuleChange]:
    raise NotImplementedError


def reject(c: RuleChange, now: datetime) -> RuleChange:
    raise NotImplementedError


def revert(rule: RuleConfig, c: RuleChange, now: datetime) -> tuple[RuleConfig, RuleChange]:
    raise NotImplementedError
