"""The maket's simulated weeks in the database: schedules, week start and lecture rules."""

from datetime import UTC, date, datetime

from sqlalchemy import select

from app.models import AutomationDecision, Classroom, Schedule
from app.services.automation import lectures_on
from scripts.seed import seed
from tests.integration.test_ingest import KEY, packet

# Wednesday of the first maket week, 10:30 Istanbul: the maket has no amfi lecture (08-10, 14-16),
# campus.json would have BIL101 (09-12)
MAKET_WED = datetime(2027, 1, 6, 7, 30, tzinfo=UTC)


async def test_campus_lectures_end_where_maket_weeks_begin(session):
    amfi = await session.scalar(select(Classroom).where(Classroom.code == "AMFI"))
    campus_day = await lectures_on(session, amfi, datetime(2026, 12, 16, 8, tzinfo=UTC))
    assert [lec.course_code for lec in campus_day] == ["BIL101"]
    maket_day = await lectures_on(session, amfi, MAKET_WED)
    assert {lec.course_code for lec in maket_day} == {"MAKET"}
    assert len(maket_day) == 7


async def test_reseed_bounds_old_open_ended_campus_lectures(session):
    row = await session.scalar(select(Schedule).where(Schedule.course_code == "BIL101"))
    row.valid_to = date(2099, 12, 31)
    await session.flush()
    assert (await seed(session))["schedules"] == 0
    assert row.valid_to == date(2027, 1, 3)


async def test_week_start_moves_past_stored_readings(client):
    first = (await client.get("/api/v1/maket/week-start")).json()
    assert first["start"] == "2027-01-04T08:00:00+03:00"
    assert first["start_epoch"] == int(datetime(2027, 1, 4, 5, tzinfo=UTC).timestamp())

    assert (
        await client.post("/api/v1/ingest/readings", json=packet(MAKET_WED), headers=KEY)
    ).status_code == 202
    after = (await client.get("/api/v1/maket/week-start")).json()
    assert after["start"] == "2027-01-11T08:00:00+03:00"


async def test_maket_week_uses_maket_lectures(client, session):
    # 12 min without motion at 10:12: no maket lecture, so the 10 min timeout empties the room;
    # under campus.json (BIL101 09-12, 15 min) the light would stay on
    motion_at = datetime(2027, 1, 6, 7, 0, tzinfo=UTC)
    await client.post("/api/v1/ingest/readings", json=packet(motion_at, motion=1), headers=KEY)
    later = datetime(2027, 1, 6, 7, 12, tzinfo=UTC)
    body = (
        await client.post("/api/v1/ingest/readings", json=packet(later, motion=0), headers=KEY)
    ).json()
    assert body["desired_state"]["AMFI-LED-1"] == "off"
    last = (
        await session.scalars(select(AutomationDecision).order_by(AutomationDecision.id))
    ).all()[-1]
    assert (last.reason_code, last.inputs["in_lecture"]) == ("R01", False)
