from datetime import UTC, datetime, timedelta

from smartcore.occupancy import next_occupancy
from smartcore.types import MotionSample, OccupancyParams, OccupancyStatus

T0 = datetime(2026, 12, 16, 7, 0, tzinfo=UTC)
PARAMS = OccupancyParams(vacancy_timeout_min=10, lecture_vacancy_timeout_min=15, stale_after_s=120)
VACANT = OccupancyStatus(state="vacant", since=T0, last_motion_at=None, last_sample_at=T0)


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def quiet(status: OccupancyStatus, until_min: float, in_lecture: bool = False) -> OccupancyStatus:
    """Feeds a no-motion sample every minute up to until_min."""
    minute = int((status.last_sample_at - T0).total_seconds() // 60) + 1
    while minute <= until_min:
        now = at(minute)
        status = next_occupancy(status, [MotionSample(now, False)], now, in_lecture, PARAMS)
        minute += 1
    return status


def test_single_motion_makes_occupied():
    s = next_occupancy(VACANT, [MotionSample(at(1), True)], at(1), False, PARAMS)
    assert s.state == "occupied"
    assert s.since == at(1)
    assert s.last_motion_at == at(1)


def test_vacant_after_tvac():
    s = next_occupancy(VACANT, [MotionSample(at(1), True)], at(1), False, PARAMS)
    s = quiet(s, 10)
    assert s.state == "occupied"
    s = quiet(s, 11)
    assert s.state == "vacant"
    assert s.since == at(11)


def test_lecture_uses_longer_tvac():
    s = next_occupancy(VACANT, [MotionSample(at(1), True)], at(1), True, PARAMS)
    s = quiet(s, 15, in_lecture=True)
    assert s.state == "occupied"
    s = quiet(s, 16, in_lecture=True)
    assert s.state == "vacant"


def test_motion_resets_timer():
    s = next_occupancy(VACANT, [MotionSample(at(1), True)], at(1), False, PARAMS)
    s = quiet(s, 8)
    s = next_occupancy(s, [MotionSample(at(9), True)], at(9), False, PARAMS)
    since = s.since
    s = quiet(s, 18)
    assert s.state == "occupied"
    assert s.since == since == at(1)
    s = quiet(s, 19)
    assert s.state == "vacant"


def test_unknown_when_no_sample_for_tstale():
    s = next_occupancy(VACANT, [MotionSample(at(1), True)], at(1), False, PARAMS)
    s = next_occupancy(s, [], at(3), False, PARAMS)
    assert s.state == "occupied"
    s = next_occupancy(s, [], at(3) + timedelta(seconds=1), False, PARAMS)
    assert s.state == "unknown"
    s = next_occupancy(s, [], at(30), False, PARAMS)
    assert s.state == "unknown"
    assert s.since == at(3) + timedelta(seconds=1)


def test_motion_after_unknown_is_occupied():
    s = OccupancyStatus(state="unknown", since=T0, last_motion_at=None, last_sample_at=None)
    s = next_occupancy(s, [], at(1), False, PARAMS)
    assert s.state == "unknown"
    s = next_occupancy(s, [MotionSample(at(2), True)], at(2), False, PARAMS)
    assert s.state == "occupied"
    assert s.since == at(2)
