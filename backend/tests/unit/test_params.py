from smartcore.params import occupancy_params, resolve_params
from smartcore.types import RuleConfig

R01 = RuleConfig(
    code="R01",
    priority=40,
    enabled=True,
    version=1,
    params={
        "vacancy_timeout_min": 10,
        "lecture_vacancy_timeout_min": 15,
        "by_room": {"KORIDOR": {"vacancy_timeout_min": 3}},
    },
)


def test_by_room_overrides_default():
    assert resolve_params(R01.params, "KORIDOR") == {
        "vacancy_timeout_min": 3,
        "lecture_vacancy_timeout_min": 15,
    }
    occ = occupancy_params(R01, "KORIDOR", stale_after_s=120)
    assert occ.vacancy_timeout_min == 3
    assert occ.lecture_vacancy_timeout_min == 15
    assert occ.stale_after_s == 120


def test_missing_room_uses_default():
    assert resolve_params(R01.params, "AMFI") == {
        "vacancy_timeout_min": 10,
        "lecture_vacancy_timeout_min": 15,
    }
    assert resolve_params({"lux_on_below": 300}, "LAB") == {"lux_on_below": 300}
    assert occupancy_params(R01, "AMFI", stale_after_s=120).vacancy_timeout_min == 10
