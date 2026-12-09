import dataclasses
import inspect
from datetime import UTC, datetime

import pytest

from smartcore import campus, engine, menu, metrics, occupancy, params, rule_changes
from smartcore.types import MotionSample, RuleConfig

SIGNATURES = {
    campus: ["load_campus", "in_lecture"],
    params: ["resolve_params", "occupancy_params"],
    occupancy: ["next_occupancy"],
    engine: ["evaluate"],
    menu: ["menu_json", "apply_value", "check_params"],
    rule_changes: ["propose", "approve", "reject", "revert"],
    metrics: ["compute_metrics", "compare"],
}


def test_public_signatures_exist():
    for module, names in SIGNATURES.items():
        for name in names:
            assert inspect.isfunction(getattr(module, name)), f"{module.__name__}.{name}"
    assert engine.ENGINE_VERSION == "1.0.0"
    assert issubclass(rule_changes.StaleChange, Exception)


def test_shared_dataclasses_are_frozen():
    sample = MotionSample(measured_at=datetime(2026, 12, 16, 9, 0, tzinfo=UTC), motion=True)
    rule = RuleConfig(code="R01", priority=40, enabled=True, version=1, params={})
    with pytest.raises(dataclasses.FrozenInstanceError):
        sample.motion = False  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        rule.version = 2  # type: ignore[misc]
