import copy
from collections.abc import Callable, Mapping
from typing import Any

from smartcore.params import resolve_params
from smartcore.types import MenuItem, RuleConfig

Bound = float | Callable[[Mapping[str, Any]], float]

MENU: dict[str, dict[str, tuple[Bound, Bound]]] = {
    "R01": {"vacancy_timeout_min": (3, 30), "lecture_vacancy_timeout_min": (10, 40)},
    "R05": {
        "lux_on_below": (100, 600),
        "lux_off_above": (lambda p: p["lux_on_below"] + 100, 900),
    },
    "R06": {
        "fan_on_above_c": (22, 32),
        "fan_off_below_c": (lambda p: p["fan_on_above_c"] - 5, lambda p: p["fan_on_above_c"] - 1),
        "min_toggle_interval_s": (0, 600),
    },
    "R07": {"after_hours_timeout_min": (1, 30)},
}


def menu_json(rules: Mapping[str, RuleConfig]) -> list[MenuItem]:
    items: list[MenuItem] = []
    for rule_code, entries in MENU.items():
        if rule_code not in rules:
            continue
        defaults = resolve_params(rules[rule_code].params, "")
        for param in entries:
            lo, hi = _bounds(rule_code, param, defaults)
            items.append({"rule_code": rule_code, "param": param, "min": lo, "max": hi})
    return items


def apply_value(
    params: Mapping[str, Any], room_code: str | None, param: str, value: float
) -> dict[str, Any]:
    new = copy.deepcopy(dict(params))
    if room_code is None:
        new[param] = value
    else:
        new.setdefault("by_room", {}).setdefault(room_code, {})[param] = value
    return new


def check_params(rule_code: str, params: Mapping[str, Any]) -> list[str]:
    if rule_code not in MENU:
        return [f"{rule_code} is not in the menu"]
    scopes = [None, *params.get("by_room", {})]
    errors = []
    for room in scopes:
        resolved = resolve_params(params, room or "")
        for param in MENU[rule_code]:
            if param not in resolved:
                continue
            lo, hi = _bounds(rule_code, param, resolved)
            if not lo <= resolved[param] <= hi:
                where = room or "default"
                errors.append(f"{rule_code} {where} {param}={resolved[param]} not in [{lo}, {hi}]")
    return errors


def _bounds(rule_code: str, param: str, params: Mapping[str, Any]) -> tuple[float, float]:
    lo, hi = MENU[rule_code][param]
    return (lo(params) if callable(lo) else lo, hi(params) if callable(hi) else hi)
