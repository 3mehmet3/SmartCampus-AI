"""Shared contracts of the pure core. Frozen: changes need both owners' approval."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, time
from typing import Any, Literal, TypedDict

OccupancyState = Literal["occupied", "vacant", "unknown"]
DeviceType = Literal["light", "fan"]
OnOff = Literal["on", "off"]
Mode = Literal["smart", "manual"]
Action = Literal["turn_on", "turn_off"]
Suppression = Literal["override_active", "min_toggle_interval"]
RuleCode = Literal["R01", "R05", "R06", "R07"]


@dataclass(frozen=True)
class MotionSample:
    measured_at: datetime
    motion: bool


@dataclass(frozen=True)
class OccupancyParams:
    vacancy_timeout_min: float
    lecture_vacancy_timeout_min: float
    stale_after_s: int


@dataclass(frozen=True)
class OccupancyStatus:
    state: OccupancyState
    since: datetime
    last_motion_at: datetime | None
    last_sample_at: datetime | None


@dataclass(frozen=True)
class DeviceSnapshot:
    code: str
    device_type: DeviceType
    state: OnOff
    last_change_at: datetime | None
    override_state: OnOff | None = None


@dataclass(frozen=True)
class RoomSnapshot:
    room_code: str
    now: datetime
    mode: Mode
    in_lecture: bool
    occupancy: OccupancyStatus
    lux: float | None
    temperature_c: float | None
    devices: tuple[DeviceSnapshot, ...]


@dataclass(frozen=True)
class RuleConfig:
    code: RuleCode
    priority: int
    enabled: bool
    version: int
    params: Mapping[str, Any]


@dataclass(frozen=True)
class Decision:
    room_code: str
    device_code: str
    action: Action
    rule_code: RuleCode
    rule_version: int
    executed: bool
    suppressed_by: Suppression | None
    inputs: Mapping[str, Any]
    params: Mapping[str, Any]


@dataclass(frozen=True)
class StepRecord:
    at: datetime
    room_code: str
    device_states: Mapping[str, OnOff]
    people: int | None


@dataclass(frozen=True)
class DeviceSpec:
    code: str
    device_type: DeviceType
    rated_power_w: float


@dataclass(frozen=True)
class SensorSpec:
    code: str
    sensor_type: Literal["motion", "light", "temperature", "mode", "power"]
    unit: str
    stale_after_s: int
    device_code: str | None = None


@dataclass(frozen=True)
class Lecture:
    day_of_week: int
    start: time
    end: time
    course_code: str


@dataclass(frozen=True)
class RoomSpec:
    code: str
    name: str
    devices: tuple[DeviceSpec, ...]
    sensors: tuple[SensorSpec, ...]
    lectures: tuple[Lecture, ...]


@dataclass(frozen=True)
class Campus:
    timezone: str
    rooms: tuple[RoomSpec, ...]
    rules: tuple[RuleConfig, ...]


class RoomMetrics(TypedDict):
    energy_wh_estimated: float
    vacant_on_minutes: float
    false_off_count: int | None
    toggle_count: int


class MetricsMeta(TypedDict):
    source: Literal["simulation", "live"]
    mode: Mode
    scenario: str | None
    seed: int | None
    period_start: str
    period_end: str
    rule_versions: dict[str, int]


class MetricsReport(MetricsMeta):
    schema_version: Literal[1]
    step_s: int
    rooms: dict[str, RoomMetrics]
    total: RoomMetrics


class ComparisonColumn(TypedDict):
    label: str
    energy_wh_estimated: float
    savings_pct: float | None
    false_off_count: int | None
    vacant_on_minutes: float


class ComparisonReport(TypedDict):
    source: Literal["simulation"]
    scenario: str
    seed: int
    columns: list[ComparisonColumn]


class MenuItem(TypedDict):
    rule_code: RuleCode
    param: str
    min: float
    max: float


class Evidence(TypedDict):
    metric: str
    room_code: str
    value: float


class Suggestion(TypedDict):
    rule_code: RuleCode
    room_code: str | None
    param: str
    current_value: float
    proposed_value: float
    rationale: str
    evidence: list[Evidence]
    expected_effect: str


class SuggestionContext(TypedDict):
    metrics: MetricsReport
    params: dict[str, dict[str, Any]]
    menu: list[MenuItem]


class RejectedSuggestion(TypedDict):
    suggestion: dict[str, Any]
    reason: str


class Explanation(TypedDict):
    summary: str
    reasons: list[str]
    data_gaps: list[str]


class DecisionRecord(TypedDict):
    decision_id: int | None
    room_code: str
    device_code: str
    action: Action
    rule_code: RuleCode
    executed: bool
    suppressed_by: Suppression | None
    evaluated_at: str
    params: dict[str, Any]
    inputs: dict[str, Any]


class LLMCallRecord(TypedDict):
    capability: Literal["decision_explanation", "recommendation"]
    requested_model: str
    used_model: str | None
    prompt_version: str
    context: dict[str, Any]
    context_hash: str
    response_text: str | None
    output_source: Literal["llm", "template", "none"]
    status: Literal[
        "success",
        "validation_failed",
        "timeout",
        "rate_limited",
        "http_error",
        "budget_exceeded",
        "disabled",
    ]
    error_message: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: int | None
    cached: bool


class ExplanationResult(TypedDict):
    explanation: Explanation
    output_source: Literal["llm", "template"]
    call: LLMCallRecord


class SuggestionResult(TypedDict):
    status: Literal["ok", "unavailable"]
    message: str | None
    accepted: list[Suggestion]
    rejected: list[RejectedSuggestion]
    call: LLMCallRecord


@dataclass(frozen=True)
class RuleChange:
    id: int
    rule_code: RuleCode
    old_params: Mapping[str, Any]
    new_params: Mapping[str, Any]
    suggestion: Suggestion
    approved_at: datetime | None = None
    rejected_at: datetime | None = None
    reverted_at: datetime | None = None


class StaleChange(Exception):
    pass
