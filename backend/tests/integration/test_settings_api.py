"""Dashboard settings: rules, manual rule changes, schedule and maket commands (V23)."""

from datetime import UTC, datetime

import httpx
from sqlalchemy import select

from app.api.v1.maket import get_bridge
from app.main import app
from app.models import AutomationRule
from app.services.maket import MaketBridge
from tests.integration.test_ingest import KEY, packet


async def test_rules_list_params_and_menu(client):
    rules = {r["code"]: r for r in (await client.get("/api/v1/rules")).json()}

    assert set(rules) == {"R01", "R05", "R06", "R07"}
    assert rules["R01"]["params"]["by_room"] == {"KORIDOR": {"vacancy_timeout_min": 3}}
    menu = {m["param"]: (m["min"], m["max"]) for m in rules["R05"]["menu"]}
    assert menu == {"lux_on_below": (100, 600), "lux_off_above": (400, 900)}
    assert rules["R05"]["version"] == 1


async def test_schedule_has_campus_and_maket_lectures(client):
    lectures = (await client.get("/api/v1/schedule")).json()

    maket = [x for x in lectures if x["course_code"] == "MAKET"]
    assert len(maket) == 21
    slots = {(x["room_code"], x["day_of_week"], x["start"], x["end"]) for x in maket}
    assert ("AMFI", 1, "08:00", "10:00") in slots
    assert any(x["course_code"] == "BIL101" for x in lectures)


async def test_manual_change_is_measured_then_approved_and_reverted(client, session):
    wednesday = packet(datetime(2027, 1, 6, 9, tzinfo=UTC), room="KORIDOR")
    await client.post("/api/v1/ingest/readings", json=wednesday, headers=KEY)
    body = {"rule_code": "R05", "room_code": None, "param": "lux_off_above", "value": 600}
    created = await client.post("/api/v1/rule-changes", json=body)

    assert created.status_code == 201
    change = created.json()
    assert change["suggestion"]["source"] == "manual"
    assert (change["suggestion"]["current_value"], change["suggestion"]["proposed_value"]) == (
        500,
        600,
    )
    assert change["measured_effect"]["scenario"] == "maket"
    assert change["measured_effect"]["verdict"] == "better"

    approved = await client.post(f"/api/v1/rule-changes/{change['id']}/approve")
    assert approved.json()["params"]["lux_off_above"] == 600
    rule = await session.scalar(select(AutomationRule).where(AutomationRule.code == "R05"))
    await session.refresh(rule)
    assert rule.version == 2

    await client.post(f"/api/v1/rule-changes/{change['id']}/revert")
    await session.refresh(rule)
    assert rule.params["lux_off_above"] == 500


async def test_manual_change_for_one_room(client):
    body = {"rule_code": "R07", "room_code": "AMFI", "param": "after_hours_timeout_min", "value": 2}
    change = (await client.post("/api/v1/rule-changes", json=body)).json()

    approved = (await client.post(f"/api/v1/rule-changes/{change['id']}/approve")).json()
    assert approved["params"] == {
        "after_hours_timeout_min": 5,
        "by_room": {"AMFI": {"after_hours_timeout_min": 2}},
    }


async def test_manual_change_is_checked_against_the_menu(client):
    cases = [
        ({"rule_code": "R05", "param": "lux_off_above", "value": 2000}, 422),
        ({"rule_code": "R05", "param": "priority", "value": 1}, 422),
        ({"rule_code": "R05", "param": "lux_off_above", "value": 500}, 422),
        ({"rule_code": "R05", "room_code": "MUTFAK", "param": "lux_off_above", "value": 600}, 422),
        ({"rule_code": "R99", "param": "lux_off_above", "value": 600}, 404),
    ]
    for body, code in cases:
        response = await client.post("/api/v1/rule-changes", json=body)
        assert response.status_code == code, body
    pending = (await client.get("/api/v1/rule-changes")).json()
    assert pending == []


async def test_maket_command_is_forwarded(client):
    seen = []

    def handler(request):
        seen.append(request.url.params.get("c"))
        return httpx.Response(200, text="ok")

    app.dependency_overrides[get_bridge] = lambda: MaketBridge(
        "http://esp32.local", httpx.MockTransport(handler)
    )
    ok = await client.post("/api/v1/maket/command", json={"command": "backend"})
    bad = await client.post("/api/v1/maket/command", json={"command": "reboot"})

    assert (ok.status_code, ok.json()) == (200, {"ok": True, "command": "backend"})
    assert bad.status_code == 422
    assert seen == ["backend"]


async def test_maket_command_without_esp32_is_502(client):
    app.dependency_overrides[get_bridge] = lambda: MaketBridge("")
    response = await client.post("/api/v1/maket/command", json={"command": "yz"})

    assert response.status_code == 502
    assert "Maket komutu iletilemedi" in response.json()["detail"]
