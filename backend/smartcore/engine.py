from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any

from smartcore.params import resolve_params
from smartcore.types import (
    Decision,
    DeviceSnapshot,
    OnOff,
    RoomSnapshot,
    RuleConfig,
    Suppression,
)

ENGINE_VERSION: str = "1.0.0"


def evaluate(snapshot: RoomSnapshot, rules: Sequence[RuleConfig]) -> list[Decision]:
    if snapshot.mode == "manual":
        return []
    resolved = {r.code: resolve_params(r.params, snapshot.room_code) for r in rules}
    min_toggle_s = resolved.get("R06", {}).get("min_toggle_interval_s", 0)
    active = sorted((r for r in rules if r.enabled), key=lambda r: r.priority)

    decisions = []
    for device in snapshot.devices:
        for rule in active:
            target = _target(rule.code, resolved[rule.code], snapshot, device)
            if target is not None:
                break
        else:
            continue
        if target == device.state:
            continue
        suppressed = _suppression(device, snapshot.now, min_toggle_s)
        decisions.append(
            Decision(
                room_code=snapshot.room_code,
                device_code=device.code,
                action="turn_on" if target == "on" else "turn_off",
                rule_code=rule.code,
                rule_version=rule.version,
                executed=suppressed is None,
                suppressed_by=suppressed,
                inputs=_inputs(snapshot, device),
                params=resolved[rule.code],
            )
        )
    return decisions


def _target(
    code: str, p: Mapping[str, Any], snap: RoomSnapshot, device: DeviceSnapshot
) -> OnOff | None:
    occupancy = snap.occupancy.state
    if code == "R01":
        return "off" if device.device_type == "light" and occupancy == "vacant" else None
    if code == "R05":
        if device.device_type != "light" or occupancy != "occupied" or snap.lux is None:
            return None
        return _hysteresis(snap.lux, p["lux_on_below"], p["lux_off_above"], on_when_low=True)
    if code == "R06":
        if device.device_type != "fan":
            return None
        if occupancy == "vacant":
            return "off"
        if occupancy != "occupied" or snap.temperature_c is None:
            return None
        return _hysteresis(
            snap.temperature_c, p["fan_off_below_c"], p["fan_on_above_c"], on_when_low=False
        )
    if code == "R07":
        if snap.in_lecture:
            return None
        last = snap.occupancy.last_motion_at
        timeout = timedelta(minutes=p["after_hours_timeout_min"])
        return "off" if last is None or snap.now - last >= timeout else None
    return None


def _hysteresis(value: float, low: float, high: float, on_when_low: bool) -> OnOff | None:
    if value < low:
        return "on" if on_when_low else "off"
    if value > high:
        return "off" if on_when_low else "on"
    return None


def _suppression(device: DeviceSnapshot, now: datetime, min_toggle_s: float) -> Suppression | None:
    if device.override_state is not None:
        return "override_active"
    if (
        device.device_type == "fan"
        and device.last_change_at is not None
        and (now - device.last_change_at).total_seconds() < min_toggle_s
    ):
        return "min_toggle_interval"
    return None


def _inputs(snap: RoomSnapshot, device: DeviceSnapshot) -> dict[str, Any]:
    last_motion = snap.occupancy.last_motion_at
    return {
        "occupancy_state": snap.occupancy.state,
        "occupancy_since": snap.occupancy.since.isoformat(),
        "last_motion_at": last_motion.isoformat() if last_motion else None,
        "minutes_since_motion": (
            round((snap.now - last_motion).total_seconds() / 60, 1) if last_motion else None
        ),
        "in_lecture": snap.in_lecture,
        "lux": snap.lux,
        "temperature_c": snap.temperature_c,
        "device_state": device.state,
        "last_change_at": device.last_change_at.isoformat() if device.last_change_at else None,
        "override_state": device.override_state,
    }
