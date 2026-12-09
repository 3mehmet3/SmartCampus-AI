from datetime import datetime

from advisor.client import LLMResult
from smartcore.campus import load_campus
from smartcore.menu import menu_json
from smartcore.types import (
    Decision,
    DecisionRecord,
    MetricsReport,
    RoomMetrics,
    SuggestionContext,
)

RULES = {r.code: r for r in load_campus().rules}


def room_metrics(wh: float, vacant_min: float, false_off: int, toggles: int) -> RoomMetrics:
    return {
        "energy_wh_estimated": wh,
        "vacant_on_minutes": vacant_min,
        "false_off_count": false_off,
        "toggle_count": toggles,
    }


def sample_metrics() -> MetricsReport:
    return {
        "source": "simulation",
        "mode": "smart",
        "scenario": "demo",
        "seed": 42,
        "period_start": "2026-12-16T05:00:00+00:00",
        "period_end": "2026-12-16T17:00:00+00:00",
        "rule_versions": {"R01": 1, "R05": 1, "R06": 1, "R07": 1},
        "schema_version": 1,
        "step_s": 10,
        "rooms": {
            "AMFI": room_metrics(8.43, 12.5, 2, 6),
            "SINIF": room_metrics(4.11, 3.2, 0, 2),
            "LAB": room_metrics(9.87, 18.7, 0, 5),
            "KORIDOR": room_metrics(1.96, 4.3, 0, 12),
        },
        "total": room_metrics(24.37, 38.7, 2, 25),
    }


def sample_context() -> SuggestionContext:
    return {
        "metrics": sample_metrics(),
        "params": {code: dict(rule.params) for code, rule in RULES.items()},
        "menu": menu_json(RULES),
    }


def record_from(decision: Decision, at: datetime, decision_id: int | None = None) -> DecisionRecord:
    return {
        "decision_id": decision_id,
        "room_code": decision.room_code,
        "device_code": decision.device_code,
        "action": decision.action,
        "rule_code": decision.rule_code,
        "executed": decision.executed,
        "suppressed_by": decision.suppressed_by,
        "evaluated_at": at.isoformat(),
        "params": dict(decision.params),
        "inputs": dict(decision.inputs),
    }


class ScriptedLLM:
    """Returns pre-written LLMResults in order and records every call."""

    def __init__(self, *answers: LLMResult | str, model: str = "scripted/model") -> None:
        self.model = model
        self._answers = list(answers)
        self.calls: list[tuple[str, str, str]] = []

    async def complete(self, system: str, user: str, context_hash: str) -> LLMResult:
        self.calls.append((system, user, context_hash))
        answer = self._answers.pop(0)
        if isinstance(answer, LLMResult):
            return answer
        return LLMResult(
            text=answer,
            used_model=self.model,
            status="success",
            error=None,
            prompt_tokens=100,
            completion_tokens=50,
            latency_ms=5,
            cached=False,
        )
