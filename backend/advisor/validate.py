import json
import re
from collections.abc import Iterable, Mapping
from decimal import Decimal
from typing import Any

from smartcore.menu import MENU, apply_value, check_params
from smartcore.params import resolve_params
from smartcore.types import (
    DecisionRecord,
    Evidence,
    Explanation,
    RejectedSuggestion,
    RoomMetrics,
    RuleConfig,
    Suggestion,
    SuggestionContext,
)

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")
METRICS = frozenset(RoomMetrics.__annotations__)


def parse_json(text: str) -> Any:
    """The first JSON value in the text; a note the model writes after it is ignored."""
    body = FENCE.sub("", text.strip())
    start = min((i for i in (body.find("{"), body.find("[")) if i >= 0), default=0)
    return json.JSONDecoder().raw_decode(body, start)[0]


def ungrounded_numbers(
    texts: Iterable[str], context: Any, allowed: Iterable[float] = ()
) -> list[str]:
    known = _context_numbers(context) | {_decimal(v) for v in allowed}
    return [n for text in texts for n in NUMBER.findall(text) if _decimal(n) not in known]


def validate_suggestions(
    raw: Any, ctx: SuggestionContext, rules: Mapping[str, RuleConfig]
) -> tuple[list[Suggestion], list[RejectedSuggestion]]:
    items = raw.get("suggestions") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return [], [{"suggestion": {"raw": raw}, "reason": "no suggestions list"}]
    accepted: list[Suggestion] = []
    rejected: list[RejectedSuggestion] = []
    for item in items:
        result = _check_suggestion(item, ctx, rules)
        if isinstance(result, str):
            suggestion = item if isinstance(item, dict) else {"raw": item}
            rejected.append({"suggestion": suggestion, "reason": result})
        else:
            accepted.append(result)
    return accepted, rejected


def validate_explanation(raw: Any, record: DecisionRecord) -> Explanation | str:
    if not isinstance(raw, dict):
        return "answer is not a JSON object"
    summary, reasons, gaps = raw.get("summary"), raw.get("reasons"), raw.get("data_gaps")
    if not isinstance(summary, str) or not summary.strip():
        return "summary missing"
    if not _str_list(reasons) or not _str_list(gaps):
        return "reasons and data_gaps must be lists of strings"
    unknown = ungrounded_numbers([summary, *reasons, *gaps], record)
    if unknown:
        return f"numbers not in context: {', '.join(unknown)}"
    return {"summary": summary, "reasons": reasons, "data_gaps": gaps}


def _check_suggestion(
    item: Any, ctx: SuggestionContext, rules: Mapping[str, RuleConfig]
) -> Suggestion | str:
    if not isinstance(item, dict):
        return "suggestion is not an object"
    for key in ("rule_code", "param", "rationale", "expected_effect"):
        if not isinstance(item.get(key), str):
            return f"{key} missing"
    for key in ("current_value", "proposed_value"):
        if not _is_number(item.get(key)):
            return f"{key} is not a number"
    rule_code, param, room = item["rule_code"], item["param"], item.get("room_code")
    if rule_code not in MENU or rule_code not in rules:
        return f"unknown rule {rule_code}"
    if param not in MENU[rule_code]:
        return f"{rule_code}.{param} is not in the menu"
    rooms = ctx["metrics"]["rooms"]
    if room is not None and room not in rooms:
        return f"unknown room {room}"

    actual = resolve_params(rules[rule_code].params, room or "").get(param)
    if actual is None or float(actual) != float(item["current_value"]):
        return f"current_value {item['current_value']} != actual {actual}"
    proposed = float(item["proposed_value"])
    if proposed == float(actual):
        return "proposed_value equals current_value"
    errors = check_params(rule_code, apply_value(rules[rule_code].params, room, param, proposed))
    if errors:
        return "; ".join(errors)

    evidence = item.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        return "evidence missing"
    checked: list[Evidence] = []
    for e in evidence:
        reason = _check_evidence(e, ctx)
        if reason:
            return reason
        checked.append({"metric": e["metric"], "room_code": e["room_code"], "value": e["value"]})

    unknown = ungrounded_numbers(
        [item["rationale"], item["expected_effect"]], _text_grounding(ctx), allowed=[proposed]
    )
    if unknown:
        return f"numbers not in context: {', '.join(unknown)}"
    return {
        "rule_code": rule_code,
        "room_code": room,
        "param": param,
        "current_value": float(item["current_value"]),
        "proposed_value": proposed,
        "rationale": item["rationale"],
        "evidence": checked,
        "expected_effect": item["expected_effect"],
    }


def _text_grounding(ctx: SuggestionContext) -> dict[str, Any]:
    """Numbers a suggestion's text may use (V16): metric values and current params."""
    metrics = ctx["metrics"]
    return {"rooms": metrics["rooms"], "total": metrics["total"], "params": ctx["params"]}


def _check_evidence(e: Any, ctx: SuggestionContext) -> str | None:
    if not isinstance(e, dict) or not _is_number(e.get("value")):
        return "evidence item malformed"
    metric, room = e.get("metric"), e.get("room_code")
    if metric not in METRICS:
        return f"unknown metric {metric}"
    metrics = ctx["metrics"]
    source = metrics["total"] if room == "TOTAL" else metrics["rooms"].get(room)
    if source is None:
        return f"unknown room {room}"
    actual = source[metric]
    if actual is None or _decimal(actual) != _decimal(e["value"]):
        return f"evidence {room}.{metric}={e['value']} not in context ({actual})"
    return None


def _context_numbers(value: Any) -> set[Decimal]:
    found: set[Decimal] = set()
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, bool) or v is None:
            continue
        if isinstance(v, int | float):
            found.add(_decimal(v))
        elif isinstance(v, str):
            found.update(_decimal(n) for n in NUMBER.findall(v))
        elif isinstance(v, Mapping):
            stack.extend(v.keys())
            stack.extend(v.values())
        elif isinstance(v, list | tuple):
            stack.extend(v)
    return found


def _decimal(v: float | int | str) -> Decimal:
    if isinstance(v, str):
        return abs(Decimal(v.replace(",", ".")))
    return abs(Decimal(repr(v)) if isinstance(v, float) else Decimal(v))


def _is_number(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def _str_list(v: Any) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)
