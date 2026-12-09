from collections.abc import Iterable, Mapping, Sequence

from smartcore.types import (
    ComparisonReport,
    DeviceSpec,
    MetricsMeta,
    MetricsReport,
    StepRecord,
)


def compute_metrics(
    steps: Iterable[StepRecord],
    devices: Mapping[str, DeviceSpec],
    step_s: int,
    meta: MetricsMeta,
) -> MetricsReport:
    raise NotImplementedError


def compare(
    baseline: MetricsReport, others: Sequence[tuple[str, MetricsReport]]
) -> ComparisonReport:
    raise NotImplementedError
