"""Measured effect of one rule change: same scenario and seed, old rules vs new rules (V17)."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any, Literal, TypedDict

from simulator.offline import run
from simulator.scenario import Scenario
from smartcore.types import Campus, MetricsReport, RuleConfig

Verdict = Literal["better", "neutral", "worse"]
METRICS = ("energy_wh_estimated", "false_off_count", "vacant_on_minutes")
EPS_WH = 0.01
EPS_MIN = 0.05


class Effect(TypedDict):
    scenario: str
    seed: int
    before: dict[str, float | int | None]
    after: dict[str, float | int | None]
    verdict: Verdict


def with_params(
    rules: Sequence[RuleConfig], rule_code: str, params: Mapping[str, Any]
) -> list[RuleConfig]:
    return [replace(r, params=dict(params)) if r.code == rule_code else r for r in rules]


def smart_report(
    scenario: Scenario, seed: int, campus: Campus, rules: Sequence[RuleConfig]
) -> MetricsReport:
    return run(scenario, "smart", seed, campus=campus, rules=rules).report


def measure_change(
    scenario: Scenario,
    seed: int,
    campus: Campus,
    rules: Sequence[RuleConfig],
    rule_code: str,
    old_params: Mapping[str, Any],
    new_params: Mapping[str, Any],
    before: MetricsReport | None = None,
) -> Effect:
    """before may be passed in when several changes share the same starting rules."""
    if before is None:
        before = smart_report(scenario, seed, campus, with_params(rules, rule_code, old_params))
    after = smart_report(scenario, seed, campus, with_params(rules, rule_code, new_params))
    return effect_of(before, after)


def effect_of(before: MetricsReport, after: MetricsReport) -> Effect:
    b = {m: before["total"][m] for m in METRICS}
    a = {m: after["total"][m] for m in METRICS}
    return {
        "scenario": after["scenario"] or "",
        "seed": after["seed"] or 0,
        "before": b,
        "after": a,
        "verdict": verdict(b, a),
    }


def verdict(before: Mapping[str, Any], after: Mapping[str, Any]) -> Verdict:
    """False offs decide first; then energy; then vacant-on minutes when energy is unchanged."""
    false_off = (after["false_off_count"] or 0) - (before["false_off_count"] or 0)
    if false_off:
        return "better" if false_off < 0 else "worse"
    energy = after["energy_wh_estimated"] - before["energy_wh_estimated"]
    if abs(energy) > EPS_WH:
        return "better" if energy < 0 else "worse"
    vacant = after["vacant_on_minutes"] - before["vacant_on_minutes"]
    if abs(vacant) > EPS_MIN:
        return "better" if vacant < 0 else "worse"
    return "neutral"
