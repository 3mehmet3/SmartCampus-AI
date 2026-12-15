"""The maket's simulated school days (firmware Akilli_Bina_YZ.ino) run through the rule engine."""

import math
import struct
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from simulator.effect import Effect, effect_of
from simulator.offline import TimedDecision, run
from simulator.scenario import Reading, Scenario
from smartcore.campus import load_campus
from smartcore.metrics import compare, compute_metrics
from smartcore.types import (
    Campus,
    ComparisonReport,
    Lecture,
    MetricsMeta,
    MetricsReport,
    RoomMetrics,
    RuleConfig,
    StepRecord,
)

# Copies of the firmware tables; tests/unit/test_maket_sim.py keeps them equal.
# DERS: one character per hour from 08:00, Monday to Friday.
DERS = {
    "AMFI": ("11001100", "00111100", "11000011", "00110000", "11110000"),
    "KORIDOR": ("00000000", "00000000", "00000000", "00000000", "00000000"),
    "SINIF": ("11110011", "11001111", "00111100", "11111100", "00110011"),
    "LAB": ("00111100", "11000011", "11110000", "00001111", "00111100"),
}
ROOM_INDEX = {"AMFI": 0, "KORIDOR": 1, "SINIF": 2, "LAB": 3}
BULUT = (0.10, 0.80, 0.45, 0.95, 0.20)
SICAK_TABAN = (25.0, 26.5, 28.0, 24.5, 29.5)
CEPHE = (0.90, 0.30, 1.00, 0.85)
CLASSIC_FAN_ON_C = 29.0

FIRST_HOUR = 8
HOURS = 8
DAY_MIN = HOURS * 60
DAYS = 5
ALL_DAYS = tuple(range(DAYS))
DAY_NAMES = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma")
STEP_S = 60
COURSE_CODE = "MAKET"
SCENARIO = "maket"
# Calendar weeks from this Monday on belong to the maket; campus.json lectures end the day before.
MAKET_EPOCH = date(2027, 1, 4)
CLASSIC = "Klasik"
INITIAL = "Kurallar (ilk)"
CURRENT = "Kurallar (şimdi)"

_M32 = 0xFFFFFFFF


def _f32(x: float) -> float:
    return struct.unpack("f", struct.pack("f", x))[0]


def rnd(a: int, b: int, c: int, salt: int) -> float:
    x = (a * 73856093 ^ b * 19349663 ^ c * 83492791 ^ (salt + 1) * 2654435761) & _M32
    x ^= x >> 13
    x = (x * 0x5BD1E995) & _M32
    x ^= x >> 15
    return _f32((x & 0xFFFF) / 65535.0)


def lecture(r: int, d: int, h: int) -> bool:
    return 0 <= h < HOURS and DERS[_CODES[r]][d][h] == "1"


def _any_lecture(d: int, h: int) -> bool:
    return lecture(0, d, h) or lecture(2, d, h) or lecture(3, d, h)


def _visit(r: int, d: int, h: int, mm: int, salt: int) -> bool:
    if rnd(r, d, h * 7 + 1, salt) >= _f32(0.35):
        return False
    start = 5 + int(_f32(rnd(r, d, h * 7 + 2, salt) * 45))
    return start <= mm < start + 3


def occupied(r: int, d: int, m: int, salt: int = 0) -> bool:
    h, mm = divmod(m, 60)
    if r == ROOM_INDEX["KORIDOR"]:
        if mm < 8 and (_any_lecture(d, h) or _any_lecture(d, h - 1)):
            return True
        return _visit(r, d, h, mm, salt)
    return lecture(r, d, h) or _visit(r, d, h, mm, salt)


def motion(r: int, d: int, m: int, salt: int = 0) -> bool:
    if not occupied(r, d, m, salt):
        return False
    h, mm = divmod(m, 60)
    if r != ROOM_INDEX["KORIDOR"] and lecture(r, d, h):
        quiet = 10 + int(_f32(rnd(r, d, h * 7 + 3, salt) * 30))
        quiet_len = 6 + int(_f32(rnd(r, d, h * 7 + 4, salt) * 5))
        if quiet <= mm < quiet + quiet_len:
            return False
        return rnd(r, d, m, salt + 100) < _f32(0.6)
    return True


def daylight(r: int, d: int, m: int) -> float:
    t = FIRST_HOUR + m / 60
    sun = max(0.0, math.sin(math.pi * (t - 6) / 12))
    g = sun * (1 - 0.75 * BULUT[d]) * CEPHE[r] + (rnd(r, d, m, 500) - 0.5) * 0.04
    return min(1.0, max(0.0, g))


def temperature(d: int, m: int, full: bool) -> float:
    return SICAK_TABAN[d] + 2.5 * m / DAY_MIN + (1.0 if full else 0.0)


_CODES = {i: code for code, i in ROOM_INDEX.items()}


def maket_lectures(room_code: str) -> list[Lecture]:
    lectures = []
    for day, hours in enumerate(DERS.get(room_code, ())):
        start = None
        for h, bit in enumerate(hours + "0"):
            if bit == "1" and start is None:
                start = h
            elif bit != "1" and start is not None:
                lectures.append(
                    Lecture(day + 1, time(FIRST_HOUR + start), time(FIRST_HOUR + h), COURSE_CODE)
                )
                start = None
    return lectures


class MaketWorld:
    """What the ESP32 sends in Backend control: lux is daylight only (0-1 -> 0-1000)."""

    def __init__(self, tz: str) -> None:
        self._zone = ZoneInfo(tz)

    def _at(self, room: str, at: datetime) -> tuple[int, int, int]:
        local = at.astimezone(self._zone)
        return ROOM_INDEX[room], local.weekday(), (local.hour - FIRST_HOUR) * 60 + local.minute

    def people(self, room: str, at: datetime) -> int:
        return int(occupied(*self._at(room, at)))

    def read(self, room: str, at: datetime, light_on: bool) -> Reading:
        r, d, m = self._at(room, at)
        return Reading(
            motion=motion(r, d, m),
            lux=round(daylight(r, d, m) * 1000, 1),
            temperature_c=round(temperature(d, m, occupied(r, d, m)), 1),
        )


@dataclass(frozen=True)
class WeekResult:
    report: MetricsReport
    steps: tuple[StepRecord, ...]
    decisions: tuple[TimedDecision, ...]


def diagnosis(week: WeekResult) -> dict[str, list[dict[str, Any]]]:
    """Which rule switched devices off with people inside, and which closed empty rooms."""
    people = {(s.at, s.room_code): s.people for s in week.steps}
    false_offs: Counter[tuple[str, str]] = Counter()
    closed: Counter[tuple[str, str]] = Counter()
    for td in week.decisions:
        d = td.decision
        if not d.executed or d.action != "turn_off":
            continue
        target = false_offs if people.get((td.at, d.room_code)) else closed
        target[(d.room_code, d.rule_code)] += 1
    return {
        "false_off_causes": [
            {"room_code": room, "rule_code": rule, "count": n}
            for (room, rule), n in sorted(false_offs.items())
        ],
        "empty_room_closed_by": [
            {"room_code": room, "rule_code": rule, "count": n}
            for (room, rule), n in sorted(closed.items())
        ],
    }


def maket_campus(campus: Campus | None = None) -> Campus:
    campus = campus or load_campus()
    rooms = tuple(replace(r, lectures=tuple(maket_lectures(r.code))) for r in campus.rooms)
    return replace(campus, rooms=rooms)


def day_start(d: int, tz: str) -> datetime:
    local = datetime.combine(MAKET_EPOCH + timedelta(days=d), time(FIRST_HOUR), ZoneInfo(tz))
    return local.astimezone(UTC)


def _day_scenario(d: int, tz: str) -> Scenario:
    start = day_start(d, tz)
    return Scenario(
        name=SCENARIO,
        start=start,
        end=start + timedelta(minutes=DAY_MIN),
        step_s=STEP_S,
        people={},
        daylight_lux={},
        temperature_c={},
        motion_prob_per_step=0.0,
        lamp_lux=0.0,
    )


def _report(
    campus: Campus,
    days: Sequence[int],
    steps: Sequence[Sequence[StepRecord]],
    mode: str,
    versions: dict,
) -> MetricsReport:
    """Days are measured apart: a device left on at 16:00 does not switch off at 08:00."""
    specs = {d.code: d for room in campus.rooms for d in room.devices}
    meta: MetricsMeta = {
        "source": "simulation",
        "mode": mode,
        "scenario": SCENARIO,
        "seed": 0,
        "period_start": day_start(days[0], campus.timezone).isoformat(),
        "period_end": (
            day_start(days[-1], campus.timezone) + timedelta(minutes=DAY_MIN)
        ).isoformat(),
        "rule_versions": versions,
    }
    reports = [compute_metrics(day, specs, STEP_S, meta) for day in steps]
    rooms = {code: _sum([r["rooms"][code] for r in reports]) for code in reports[0]["rooms"]}
    return {**reports[0], "rooms": rooms, "total": _sum(list(rooms.values()))}


def _sum(parts: Sequence[RoomMetrics]) -> RoomMetrics:
    return {
        "energy_wh_estimated": round(sum(p["energy_wh_estimated"] for p in parts), 2),
        "vacant_on_minutes": round(sum(p["vacant_on_minutes"] for p in parts), 1),
        "false_off_count": sum(p["false_off_count"] or 0 for p in parts),
        "toggle_count": sum(p["toggle_count"] for p in parts),
    }


def run_week(
    rules: Sequence[RuleConfig], campus: Campus | None = None, days: Sequence[int] = ALL_DAYS
) -> WeekResult:
    """Each school day 08:00-16:00 from a fresh start, as on the maket; one step per sim-minute."""
    campus = maket_campus(campus)
    world = MaketWorld(campus.timezone)
    runs = [
        run(_day_scenario(d, campus.timezone), "smart", 0, campus=campus, rules=rules, world=world)
        for d in days
    ]
    versions = {r.code: r.version for r in rules}
    return WeekResult(
        _report(campus, days, [r.steps for r in runs], "smart", versions),
        tuple(s for r in runs for s in r.steps),
        tuple(x for r in runs for x in r.decisions),
    )


def classic_week(campus: Campus | None = None, days: Sequence[int] = ALL_DAYS) -> MetricsReport:
    """Firmware Klasik: lights on all school day; a fan stays on once its room passes 29 °C."""
    campus = maket_campus(campus)
    steps_by_day = []
    for d in days:
        steps = []
        fan_on: dict[str, bool] = {}
        start = day_start(d, campus.timezone)
        for m in range(DAY_MIN):
            at = start + timedelta(minutes=m)
            for room in campus.rooms:
                r = ROOM_INDEX[room.code]
                full = occupied(r, d, m)
                if temperature(d, m, full) > CLASSIC_FAN_ON_C:
                    fan_on[room.code] = True
                states = {
                    dev.code: "on" if dev.device_type == "light" or fan_on.get(room.code) else "off"
                    for dev in room.devices
                }
                steps.append(StepRecord(at, room.code, states, int(full)))
        steps_by_day.append(steps)
    return _report(campus, days, steps_by_day, "manual", {})


def comparison(
    initial: Sequence[RuleConfig],
    current: Sequence[RuleConfig],
    campus: Campus | None = None,
    days: Sequence[int] = ALL_DAYS,
) -> ComparisonReport:
    report = compare(
        classic_week(campus, days),
        [
            (INITIAL, run_week(initial, campus, days).report),
            (CURRENT, run_week(current, campus, days).report),
        ],
    )
    report["columns"][0]["label"] = CLASSIC
    return report


def measure_change(
    rules: Sequence[RuleConfig],
    rule_code: str,
    old_params: dict,
    new_params: dict,
    campus: Campus | None = None,
    days: Sequence[int] = ALL_DAYS,
) -> Effect:
    def week(params: dict) -> MetricsReport:
        changed = [replace(r, params=dict(params)) if r.code == rule_code else r for r in rules]
        return run_week(changed, campus, days).report

    return effect_of(week(old_params), week(new_params))
