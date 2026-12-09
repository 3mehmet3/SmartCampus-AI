from dataclasses import replace

from smartcore.campus import load_campus
from smartcore.menu import apply_value, check_params, menu_json

RULES = {r.code: r for r in load_campus().rules}


def bounds(menu, rule_code, param):
    [item] = [i for i in menu if i["rule_code"] == rule_code and i["param"] == param]
    return item["min"], item["max"]


def test_menu_json_resolves_dependent_bounds():
    menu = menu_json(RULES)
    assert len(menu) == 8
    assert bounds(menu, "R01", "vacancy_timeout_min") == (3, 30)
    assert bounds(menu, "R05", "lux_off_above") == (400, 900)
    assert bounds(menu, "R06", "fan_off_below_c") == (21, 25)
    assert bounds(menu, "R07", "after_hours_timeout_min") == (1, 30)

    r05 = replace(RULES["R05"], params=apply_value(RULES["R05"].params, None, "lux_on_below", 350))
    assert bounds(menu_json({**RULES, "R05": r05}), "R05", "lux_off_above") == (450, 900)
    assert menu_json({"R07": RULES["R07"]}) == [
        {"rule_code": "R07", "param": "after_hours_timeout_min", "min": 1, "max": 30}
    ]


def test_check_params_checks_each_room():
    for code, rule in RULES.items():
        assert check_params(code, rule.params) == []

    r01 = apply_value(RULES["R01"].params, "KORIDOR", "vacancy_timeout_min", 2)
    assert r01["by_room"]["KORIDOR"] == {"vacancy_timeout_min": 2}
    assert RULES["R01"].params["by_room"]["KORIDOR"] == {"vacancy_timeout_min": 3}
    [error] = check_params("R01", r01)
    assert "KORIDOR" in error and "vacancy_timeout_min" in error

    # LAB on-threshold alone is in range, but breaks the dependent off-threshold
    r05 = apply_value(RULES["R05"].params, "LAB", "lux_on_below", 450)
    [error] = check_params("R05", r05)
    assert "LAB" in error and "lux_off_above" in error

    r06 = apply_value(RULES["R06"].params, None, "fan_off_below_c", 26)
    assert len(check_params("R06", r06)) == 1
    assert check_params("R02", {}) == ["R02 is not in the menu"]
