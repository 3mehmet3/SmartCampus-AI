from collections.abc import Mapping
from typing import Any

from smartcore.types import MenuItem, RuleConfig


def menu_json(rules: Mapping[str, RuleConfig]) -> list[MenuItem]:
    raise NotImplementedError


def apply_value(
    params: Mapping[str, Any], room_code: str | None, param: str, value: float
) -> dict[str, Any]:
    raise NotImplementedError


def check_params(rule_code: str, params: Mapping[str, Any]) -> list[str]:
    raise NotImplementedError
