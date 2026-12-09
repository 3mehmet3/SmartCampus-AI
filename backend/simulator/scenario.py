import json
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_TEMPERATURE_C = 21.0
LUX_NOISE_SD = 10.0
TEMPERATURE_NOISE_SD = 0.1

Profile = tuple[tuple[datetime, float], ...]


@dataclass(frozen=True)
class Presence:
    enter: datetime
    leave: datetime
    count: int
    still: tuple[tuple[datetime, datetime], ...] = ()


@dataclass(frozen=True)
class Scenario:
    name: str
    start: datetime
    end: datetime
    step_s: int
    people: Mapping[str, tuple[Presence, ...]]
    daylight_lux: Mapping[str, Profile]
    temperature_c: Mapping[str, Profile]
    motion_prob_per_step: float
    lamp_lux: float


@dataclass(frozen=True)
class Reading:
    motion: bool
    lux: float
    temperature_c: float


def load_scenario(path: Path, tz: str) -> Scenario:
    data = json.loads(path.read_text(encoding="utf-8"))
    day = date.fromisoformat(data["date"])
    zone = ZoneInfo(tz)

    def at(hhmm: str) -> datetime:
        return datetime.combine(day, time.fromisoformat(hhmm), zone).astimezone(UTC)

    def profiles(key: str) -> dict[str, Profile]:
        return {
            room: tuple((at(t), float(v)) for t, v in points)
            for room, points in data.get(key, {}).items()
        }

    return Scenario(
        name=data["name"],
        start=at(data["start"]),
        end=at(data["end"]),
        step_s=data["step_s"],
        people={
            room: tuple(
                Presence(
                    enter=at(p["enter"]),
                    leave=at(p["leave"]),
                    count=p["count"],
                    still=tuple((at(a), at(b)) for a, b in p.get("still", [])),
                )
                for p in visits
            )
            for room, visits in data.get("people", {}).items()
        },
        daylight_lux=profiles("daylight_lux"),
        temperature_c=profiles("temperature_c"),
        motion_prob_per_step=data["motion_prob_per_step"],
        lamp_lux=data.get("lamp_lux", 150),
    )


class RoomModel:
    """Seeded sensor model; every read draws the same amount of randomness."""

    def __init__(self, scenario: Scenario, seed: int) -> None:
        self.scenario = scenario
        self._rng = random.Random(seed)

    def people(self, room: str, at: datetime) -> int:
        return sum(p.count for p in self.scenario.people.get(room, ()) if p.enter <= at < p.leave)

    def read(self, room: str, at: datetime, light_on: bool) -> Reading:
        motion_roll = self._rng.random()
        lux_noise = self._rng.gauss(0, LUX_NOISE_SD)
        temperature_noise = self._rng.gauss(0, TEMPERATURE_NOISE_SD)

        moving = any(
            p.enter <= at < p.leave and not any(a <= at < b for a, b in p.still)
            for p in self.scenario.people.get(room, ())
        )
        daylight = _interpolate(self.scenario.daylight_lux.get(room, ()), at, 0.0)
        lux = max(0.0, daylight + (self.scenario.lamp_lux if light_on else 0.0) + lux_noise)
        temperature = _interpolate(
            self.scenario.temperature_c.get(room, ()), at, BASE_TEMPERATURE_C
        )
        return Reading(
            motion=moving and motion_roll < self.scenario.motion_prob_per_step,
            lux=round(lux),
            temperature_c=round(temperature + temperature_noise, 1),
        )


def _interpolate(points: Sequence[tuple[datetime, float]], at: datetime, default: float) -> float:
    if not points:
        return default
    if at <= points[0][0]:
        return points[0][1]
    for (t0, v0), (t1, v1) in zip(points, points[1:], strict=False):
        if at <= t1:
            return v0 + (v1 - v0) * (at - t0) / (t1 - t0)
    return points[-1][1]
