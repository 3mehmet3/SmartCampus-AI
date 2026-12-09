from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta

from smartcore.types import MotionSample, OccupancyParams, OccupancyState, OccupancyStatus


def next_occupancy(
    prev: OccupancyStatus,
    samples: Sequence[MotionSample],
    now: datetime,
    in_lecture: bool,
    params: OccupancyParams,
) -> OccupancyStatus:
    last_sample_at = _latest([prev.last_sample_at, *(s.measured_at for s in samples)])
    last_motion_at = _latest([prev.last_motion_at, *(s.measured_at for s in samples if s.motion)])

    tvac_min = params.lecture_vacancy_timeout_min if in_lecture else params.vacancy_timeout_min
    state: OccupancyState
    if last_sample_at is None or now - last_sample_at > timedelta(seconds=params.stale_after_s):
        state = "unknown"
    elif last_motion_at is not None and now - last_motion_at < timedelta(minutes=tvac_min):
        state = "occupied"
    else:
        state = "vacant"

    return OccupancyStatus(
        state=state,
        since=prev.since if state == prev.state else now,
        last_motion_at=last_motion_at,
        last_sample_at=last_sample_at,
    )


def _latest(times: Iterable[datetime | None]) -> datetime | None:
    return max((t for t in times if t is not None), default=None)
