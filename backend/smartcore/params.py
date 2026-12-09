from collections.abc import Mapping
from typing import Any

from smartcore.types import OccupancyParams, RuleConfig


def resolve_params(params: Mapping[str, Any], room_code: str) -> dict[str, Any]:
    resolved = {k: v for k, v in params.items() if k != "by_room"}
    resolved.update(params.get("by_room", {}).get(room_code, {}))
    return resolved


def occupancy_params(r01: RuleConfig, room_code: str, stale_after_s: int) -> OccupancyParams:
    p = resolve_params(r01.params, room_code)
    return OccupancyParams(
        vacancy_timeout_min=p["vacancy_timeout_min"],
        lecture_vacancy_timeout_min=p["lecture_vacancy_timeout_min"],
        stale_after_s=stale_after_s,
    )
