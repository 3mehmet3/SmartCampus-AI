from collections.abc import Sequence
from datetime import datetime

from smartcore.types import MotionSample, OccupancyParams, OccupancyStatus


def next_occupancy(
    prev: OccupancyStatus,
    samples: Sequence[MotionSample],
    now: datetime,
    in_lecture: bool,
    params: OccupancyParams,
) -> OccupancyStatus:
    raise NotImplementedError
