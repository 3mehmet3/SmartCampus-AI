from collections.abc import Sequence

from smartcore.types import Decision, RoomSnapshot, RuleConfig

ENGINE_VERSION: str = "1.0.0"


def evaluate(snapshot: RoomSnapshot, rules: Sequence[RuleConfig]) -> list[Decision]:
    raise NotImplementedError
