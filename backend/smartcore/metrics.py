from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence

from smartcore.types import (
    ComparisonColumn,
    ComparisonReport,
    DeviceSpec,
    MetricsMeta,
    MetricsReport,
    RoomMetrics,
    StepRecord,
)


def compute_metrics(
    steps: Iterable[StepRecord],
    devices: Mapping[str, DeviceSpec],
    step_s: int,
    meta: MetricsMeta,
) -> MetricsReport:
    by_room: dict[str, list[StepRecord]] = defaultdict(list)
    for step in steps:
        by_room[step.room_code].append(step)

    raw = {
        room: _room_totals(sorted(room_steps, key=lambda s: s.at), devices, step_s)
        for room, room_steps in by_room.items()
    }
    total = _RoomTotals()
    for t in raw.values():
        total.add(t)

    return {
        **meta,
        "schema_version": 1,
        "step_s": step_s,
        "rooms": {room: t.rounded() for room, t in raw.items()},
        "total": total.rounded(),
    }


def compare(
    baseline: MetricsReport, others: Sequence[tuple[str, MetricsReport]]
) -> ComparisonReport:
    base_wh = baseline["total"]["energy_wh_estimated"]
    columns = [_column("Manuel", baseline, None)]
    for label, report in others:
        wh = report["total"]["energy_wh_estimated"]
        savings = round((base_wh - wh) / base_wh * 100, 1) if base_wh > 0 else None
        columns.append(_column(label, report, savings))
    return {
        "source": "simulation",
        "scenario": baseline["scenario"] or "",
        "seed": baseline["seed"] or 0,
        "columns": columns,
    }


class _RoomTotals:
    def __init__(self) -> None:
        self.wh = 0.0
        self.vacant_on_s = 0.0
        self.false_off: int | None = 0
        self.toggles = 0

    def add(self, other: "_RoomTotals") -> None:
        self.wh += other.wh
        self.vacant_on_s += other.vacant_on_s
        self.toggles += other.toggles
        if self.false_off is None or other.false_off is None:
            self.false_off = None
        else:
            self.false_off += other.false_off

    def rounded(self) -> RoomMetrics:
        return {
            "energy_wh_estimated": round(self.wh, 2),
            "vacant_on_minutes": round(self.vacant_on_s / 60, 1),
            "false_off_count": self.false_off,
            "toggle_count": self.toggles,
        }


def _room_totals(
    steps: Sequence[StepRecord], devices: Mapping[str, DeviceSpec], step_s: int
) -> _RoomTotals:
    t = _RoomTotals()
    false_off = 0
    prev: Mapping[str, str] | None = None
    for step in steps:
        for code, state in step.device_states.items():
            if state == "on":
                t.wh += devices[code].rated_power_w * step_s / 3600
                if step.people == 0:
                    t.vacant_on_s += step_s
            if prev is None or code not in prev or prev[code] == state:
                continue
            t.toggles += 1
            if state == "off" and step.people:
                false_off += 1
        prev = step.device_states
    t.false_off = false_off if all(s.people is not None for s in steps) else None
    return t


def _column(label: str, report: MetricsReport, savings: float | None) -> ComparisonColumn:
    total = report["total"]
    return {
        "label": label,
        "energy_wh_estimated": total["energy_wh_estimated"],
        "savings_pct": savings,
        "false_off_count": total["false_off_count"],
        "vacant_on_minutes": total["vacant_on_minutes"],
    }
