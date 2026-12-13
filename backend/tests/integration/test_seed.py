"""Running the seed twice creates no duplicates."""

from sqlalchemy import func, select

from app.models import AutomationRule, Classroom, Device, Sensor
from scripts.seed import seed


async def _counts(db_session) -> dict[str, int]:
    out = {}
    for name, model in {
        "classrooms": Classroom,
        "devices": Device,
        "sensors": Sensor,
        "rules": AutomationRule,
    }.items():
        out[name] = await db_session.scalar(select(func.count()).select_from(model))
    return out


async def test_seed_twice_is_idempotent(db_session):
    first = await seed(db_session)
    await db_session.flush()
    counts_after_first = await _counts(db_session)

    second = await seed(db_session)
    await db_session.flush()

    assert first == {"classrooms": 4, "devices": 6, "sensors": 16, "schedules": 24, "rules": 4}
    assert second == {"classrooms": 0, "devices": 0, "sensors": 0, "schedules": 0, "rules": 0}
    assert await _counts(db_session) == counts_after_first

    rule = await db_session.scalar(select(AutomationRule).where(AutomationRule.code == "R01"))
    assert rule.params["by_room"] == {"KORIDOR": {"vacancy_timeout_min": 3}}
