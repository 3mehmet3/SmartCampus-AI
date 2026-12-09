from collections.abc import Mapping
from typing import Any

from smartcore.types import OccupancyParams, RuleConfig


def resolve_params(params: Mapping[str, Any], room_code: str) -> dict[str, Any]:
    raise NotImplementedError


def occupancy_params(r01: RuleConfig, room_code: str, stale_after_s: int) -> OccupancyParams:
    raise NotImplementedError
