import copy
from collections.abc import Mapping
from datetime import datetime

from smartcore.menu import menu_json
from smartcore.types import (
    Decision,
    DecisionRecord,
    MetricsReport,
    RuleConfig,
    SuggestionContext,
)


def suggestion_context(
    metrics: MetricsReport, rules: Mapping[str, RuleConfig]
) -> SuggestionContext:
    return {
        "metrics": copy.deepcopy(metrics),
        "params": {code: copy.deepcopy(dict(rule.params)) for code, rule in rules.items()},
        "menu": menu_json(rules),
    }


def decision_record(
    decision: Decision, evaluated_at: datetime, decision_id: int | None = None
) -> DecisionRecord:
    return {
        "decision_id": decision_id,
        "room_code": decision.room_code,
        "device_code": decision.device_code,
        "action": decision.action,
        "rule_code": decision.rule_code,
        "executed": decision.executed,
        "suppressed_by": decision.suppressed_by,
        "evaluated_at": evaluated_at.isoformat(),
        "params": copy.deepcopy(dict(decision.params)),
        "inputs": copy.deepcopy(dict(decision.inputs)),
    }
