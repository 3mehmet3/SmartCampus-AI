import csv
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

from simulator.manual import ButtonChart, states_at
from simulator.scenario import Reading, RoomModel, Scenario
from smartcore.campus import in_lecture, load_campus
from smartcore.engine import evaluate
from smartcore.metrics import compute_metrics
from smartcore.occupancy import next_occupancy
from smartcore.params import occupancy_params
from smartcore.types import (
    Campus,
    Decision,
    DeviceSnapshot,
    MetricsReport,
    Mode,
    MotionSample,
    OccupancyStatus,
    RoomSnapshot,
    RuleConfig,
    StepRecord,
)


class World(Protocol):
    def people(self, room: str, at: datetime) -> int: ...

    def read(self, room: str, at: datetime, light_on: bool) -> Reading: ...


@dataclass(frozen=True)
class TimedDecision:
    at: datetime
    decision: Decision


@dataclass(frozen=True)
class RunResult:
    report: MetricsReport
    steps: tuple[StepRecord, ...]
    decisions: tuple[TimedDecision, ...]


def run(
    scenario: Scenario,
    mode: Mode,
    seed: int,
    out: Path | None = None,
    *,
    campus: Campus | None = None,
    rules: Sequence[RuleConfig] | None = None,
    chart: ButtonChart | None = None,
    world: World | None = None,
) -> RunResult:
    """Run the scenario step by step; write metrics, ground truth and decisions to out if given."""
    if mode == "manual" and chart is None:
        raise ValueError("manual mode needs a button chart")
    campus = campus or load_campus()
    rules = tuple(campus.rules if rules is None else rules)
    tz = campus.timezone
    r01 = next(r for r in rules if r.code == "R01")
    model = world or RoomModel(scenario, seed)

    occ_params = {
        room.code: occupancy_params(
            r01, room.code, next(s.stale_after_s for s in room.sensors if s.sensor_type == "motion")
        )
        for room in campus.rooms
    }
    occupancy = {
        room.code: OccupancyStatus("unknown", scenario.start, None, None) for room in campus.rooms
    }
    devices = {
        room.code: {
            d.code: DeviceSnapshot(d.code, d.device_type, "off", None) for d in room.devices
        }
        for room in campus.rooms
    }
    last_suppressed: dict[str, tuple[str, str | None]] = {}

    steps: list[StepRecord] = []
    decisions: list[TimedDecision] = []
    step = timedelta(seconds=scenario.step_s)
    t = scenario.start
    while t < scenario.end:
        for room in campus.rooms:
            room_devices = devices[room.code]
            people = model.people(room.code, t)
            light_on = any(
                d.device_type == "light" and d.state == "on" for d in room_devices.values()
            )
            reading = model.read(room.code, t, light_on=light_on)
            lecture = in_lecture(room.lectures, t, tz)

            if mode == "manual":
                for code, state in states_at(chart, room_devices, t).items():
                    if state != room_devices[code].state:
                        room_devices[code] = replace(
                            room_devices[code], state=state, last_change_at=t
                        )
            else:
                occupancy[room.code] = next_occupancy(
                    occupancy[room.code],
                    [MotionSample(t, reading.motion)],
                    t,
                    lecture,
                    occ_params[room.code],
                )
                snapshot = RoomSnapshot(
                    room_code=room.code,
                    now=t,
                    mode="smart",
                    in_lecture=lecture,
                    occupancy=occupancy[room.code],
                    lux=reading.lux,
                    temperature_c=reading.temperature_c,
                    devices=tuple(room_devices.values()),
                )
                suppressed_now: dict[str, tuple[str, str | None]] = {}
                for d in evaluate(snapshot, rules):
                    if d.executed:
                        state = "on" if d.action == "turn_on" else "off"
                        room_devices[d.device_code] = replace(
                            room_devices[d.device_code], state=state, last_change_at=t
                        )
                        decisions.append(TimedDecision(t, d))
                        continue
                    key = (d.action, d.suppressed_by)
                    suppressed_now[d.device_code] = key
                    if last_suppressed.get(d.device_code) != key:
                        decisions.append(TimedDecision(t, d))
                for code in room_devices:
                    if code in suppressed_now:
                        last_suppressed[code] = suppressed_now[code]
                    else:
                        last_suppressed.pop(code, None)

            steps.append(
                StepRecord(t, room.code, {c: d.state for c, d in room_devices.items()}, people)
            )
        t += step

    specs = {d.code: d for room in campus.rooms for d in room.devices}
    report = compute_metrics(
        steps,
        specs,
        scenario.step_s,
        {
            "source": "simulation",
            "mode": mode,
            "scenario": scenario.name,
            "seed": seed,
            "period_start": scenario.start.isoformat(),
            "period_end": scenario.end.isoformat(),
            "rule_versions": {r.code: r.version for r in rules},
        },
    )
    result = RunResult(report, tuple(steps), tuple(decisions))
    if out is not None:
        write_outputs(result, out)
    return result


def write_outputs(result: RunResult, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(
        json.dumps(result.report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with (out / "ground_truth.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["at", "room_code", "people"])
        for s in result.steps:
            writer.writerow([s.at.isoformat(), s.room_code, s.people])
    with (out / "decisions.jsonl").open("w", encoding="utf-8") as f:
        for td in result.decisions:
            row = {"at": td.at.isoformat(), **asdict(td.decision)}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
