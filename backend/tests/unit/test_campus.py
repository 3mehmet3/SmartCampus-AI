from datetime import UTC, datetime

from smartcore.campus import in_lecture, load_campus


def test_four_rooms_two_fans():
    campus = load_campus()
    assert [r.code for r in campus.rooms] == ["AMFI", "SINIF", "LAB", "KORIDOR"]
    devices = [d for r in campus.rooms for d in r.devices]
    lights = [d for d in devices if d.device_type == "light"]
    fans = [d for d in devices if d.device_type == "fan"]
    assert len(lights) == 4
    assert [f.code for f in fans] == ["AMFI-FAN-1", "LAB-FAN-1"]
    assert round(sum(d.rated_power_w for d in lights), 2) == 8.76
    assert round(sum(d.rated_power_w for d in fans), 2) == 2.58
    for room in campus.rooms:
        types = sorted(s.sensor_type for s in room.sensors)
        assert types == ["light", "mode", "motion", "temperature"]
        assert all(s.stale_after_s == 120 for s in room.sensors)
    assert {r.code for r in campus.rules} == {"R01", "R05", "R06", "R07"}


def test_in_lecture_uses_istanbul_time():
    campus = load_campus()
    amfi = next(r for r in campus.rooms if r.code == "AMFI")
    # Wednesday 2026-12-16, lecture 09:00-12:00 Istanbul (UTC+3)
    assert not in_lecture(amfi.lectures, datetime(2026, 12, 16, 5, 59, tzinfo=UTC), campus.timezone)
    assert in_lecture(amfi.lectures, datetime(2026, 12, 16, 6, 0, tzinfo=UTC), campus.timezone)
    assert in_lecture(amfi.lectures, datetime(2026, 12, 16, 8, 59, tzinfo=UTC), campus.timezone)
    assert not in_lecture(amfi.lectures, datetime(2026, 12, 16, 9, 0, tzinfo=UTC), campus.timezone)
    assert not in_lecture(amfi.lectures, datetime(2026, 12, 17, 7, 0, tzinfo=UTC), campus.timezone)
