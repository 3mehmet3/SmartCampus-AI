"""AI endpoints against real PostgreSQL with a scripted LLM (no network)."""

import json
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from advisor.client import OpenRouterClient
from app.main import app
from app.models import AutomationDecision, AutomationRule, LLMInteraction
from app.models import RuleChange as RuleChangeRow
from app.services.advisor import get_llm_client
from simulator.maket import run_week
from smartcore.campus import load_campus
from tests.fakes import ScriptedLLM
from tests.integration.test_ingest import T0, packet, post

CAMPUS = load_campus()
WEDNESDAY = 2
WEEK_TOTAL = run_week(CAMPUS.rules, days=(WEDNESDAY,)).report["total"]
# The maket ran its first Wednesday: suggestions and measurements use that day
MAKET_WED = datetime(2027, 1, 6, 9, tzinfo=UTC)


@pytest.fixture(autouse=True)
async def maket_ran_wednesday(client):
    assert (await post(client, packet(MAKET_WED, room="KORIDOR"))).status_code == 202


def lux_suggestion(param: str, current: float, proposed: float) -> dict:
    return {
        "rule_code": "R05",
        "room_code": None,
        "param": param,
        "current_value": current,
        "proposed_value": proposed,
        "rationale": "Gün ışığı yeterliyken lambalar gereksiz açılıyor.",
        "evidence": [
            {
                "metric": "energy_wh_estimated",
                "room_code": "TOTAL",
                "value": WEEK_TOTAL["energy_wh_estimated"],
            }
        ],
        "expected_effect": "Enerji tüketimi azalır.",
    }


@pytest.fixture
def llm():
    scripted = ScriptedLLM(
        json.dumps(
            {
                "suggestions": [
                    lux_suggestion("lux_on_below", 300, 250),
                    lux_suggestion("lux_off_above", 500, 450),
                ]
            },
            ensure_ascii=False,
        )
    )
    app.dependency_overrides[get_llm_client] = lambda: scripted
    return scripted


async def suggest(client) -> list[int]:
    body = (await client.post("/api/v1/llm/suggestions")).json()
    return [c["id"] for c in body["rule_changes"]]


async def r05(session) -> AutomationRule:
    rule = await session.scalar(select(AutomationRule).where(AutomationRule.code == "R05"))
    await session.refresh(rule)
    return rule


async def test_suggestions_create_pending_rule_changes_and_log_interaction(client, session, llm):
    body = (await client.post("/api/v1/llm/suggestions")).json()

    assert (body["status"], body["message"], body["rejected"]) == ("ok", None, [])
    assert [c["suggestion"]["param"] for c in body["rule_changes"]] == [
        "lux_on_below",
        "lux_off_above",
    ]
    interaction = await session.get(LLMInteraction, body["interaction_id"])
    assert (interaction.capability, interaction.status, interaction.output_source) == (
        "recommendation",
        "success",
        "llm",
    )
    assert set(interaction.context) == {"metrics", "params", "menu", "diagnosis"}
    assert interaction.context["metrics"]["scenario"] == "maket"
    rows = list(await session.scalars(select(RuleChangeRow).order_by(RuleChangeRow.id)))
    assert [r.llm_interaction_id for r in rows] == [interaction.id] * 2
    assert rows[0].new_params["lux_on_below"] == 250
    assert rows[0].approved_at is None

    pending = (await client.get("/api/v1/rule-changes")).json()
    assert {c["status"] for c in pending} == {"pending"}
    assert set(pending[0]) == {
        "id",
        "rule_code",
        "status",
        "suggestion",
        "approved_at",
        "reverted_at",
        "measured_effect",
    }
    [(_, user, _)] = llm.calls
    assert "readings" not in user


async def test_suggestions_measured_worse_are_rejected_not_pending(client, session):
    corridor = {
        **lux_suggestion("vacancy_timeout_min", 3, 5),
        "rule_code": "R01",
        "room_code": "KORIDOR",
    }
    scripted = ScriptedLLM(json.dumps({"suggestions": [corridor]}, ensure_ascii=False))
    app.dependency_overrides[get_llm_client] = lambda: scripted

    body = (await client.post("/api/v1/llm/suggestions")).json()

    assert (body["status"], body["rule_changes"]) == ("ok", [])
    [rejected] = body["rejected"]
    assert rejected["reason"] == "maket gününde kötüleştirdi"
    assert rejected["suggestion"]["room_code"] == "KORIDOR"
    assert list(await session.scalars(select(RuleChangeRow))) == []


async def test_approve_updates_params_and_next_decision_uses_them(client, session, llm):
    first, _ = await suggest(client)
    body = (await client.post(f"/api/v1/rule-changes/{first}/approve")).json()

    assert (body["status"], body["rule_code"], body["version"]) == ("approved", "R05", 2)
    assert body["params"]["lux_on_below"] == 250
    assert (await r05(session)).params["lux_on_below"] == 250

    desired = (await post(client, packet(T0, lux=270))).json()["desired_state"]
    assert desired["AMFI-LED-1"] == "off"
    await post(client, packet(T0, room="SINIF", lux=200))
    decision = await session.scalar(
        select(AutomationDecision).order_by(AutomationDecision.id.desc()).limit(1)
    )
    assert decision.rule_params["lux_on_below"] == 250


async def test_reject_leaves_params(client, session, llm):
    first, _ = await suggest(client)
    body = (await client.post(f"/api/v1/rule-changes/{first}/reject")).json()

    assert (body["status"], body["version"]) == ("rejected", 1)
    rule = await r05(session)
    assert (rule.params["lux_on_below"], rule.version) == (300, 1)
    assert (await client.post(f"/api/v1/rule-changes/{first}/approve")).status_code == 409
    statuses = {
        c["id"]: c["status"]
        for c in (await client.get("/api/v1/rule-changes", params={"status": "all"})).json()
    }
    assert statuses[first] == "rejected"


async def test_revert_restores_params(client, session, llm):
    first, _ = await suggest(client)
    await client.post(f"/api/v1/rule-changes/{first}/approve")
    body = (await client.post(f"/api/v1/rule-changes/{first}/revert")).json()

    assert (body["status"], body["version"], body["params"]["lux_on_below"]) == (
        "approved",
        3,
        300,
    )
    [change] = [
        c
        for c in (await client.get("/api/v1/rule-changes", params={"status": "approved"})).json()
        if c["id"] == first
    ]
    assert change["reverted_at"] is not None
    assert (await client.post(f"/api/v1/rule-changes/{first}/revert")).status_code == 409


async def test_approve_stale_returns_409(client, session):
    answer = json.dumps({"suggestions": [lux_suggestion("lux_on_below", 300, 250)]})
    scripted = ScriptedLLM(answer, answer)
    app.dependency_overrides[get_llm_client] = lambda: scripted
    [first] = await suggest(client)
    [same_setting] = await suggest(client)
    assert (await client.post(f"/api/v1/rule-changes/{first}/approve")).status_code == 200

    response = await client.post(f"/api/v1/rule-changes/{same_setting}/approve")

    assert response.status_code == 409
    rule = await r05(session)
    assert (rule.params["lux_on_below"], rule.version) == (250, 2)
    assert (await client.post("/api/v1/rule-changes/999999/approve")).status_code == 404


async def test_explain_without_key_returns_template_and_logs(client, session):
    no_key = OpenRouterClient(None, "m", [], 5, 40, lambda: date(2026, 12, 17))
    app.dependency_overrides[get_llm_client] = lambda: no_key
    await post(client, packet(T0))
    await post(client, packet(T0 + timedelta(minutes=11), motion=0, lux=420))
    decisions = (await client.get("/api/v1/decisions")).json()

    body = (await client.post(f"/api/v1/llm/explain/{decisions[0]['id']}")).json()

    assert (body["decision_id"], body["output_source"], body["model"]) == (
        decisions[0]["id"],
        "template",
        None,
    )
    assert body["explanation"]["summary"]
    interaction = await session.get(LLMInteraction, body["interaction_id"])
    assert (interaction.capability, interaction.status, interaction.output_source) == (
        "decision_explanation",
        "disabled",
        "template",
    )
    assert interaction.decision_id == decisions[0]["id"]
    assert (await client.post("/api/v1/llm/explain/999999")).status_code == 404


async def test_suggestions_and_listing_carry_measured_effect(client, llm):
    body = (await client.post("/api/v1/llm/suggestions")).json()
    effects = [c["measured_effect"] for c in body["rule_changes"]]

    assert len(effects) == 2
    for effect in effects:
        assert (effect["scenario"], effect["seed"]) == ("maket", 0)
        assert effect["before"]["energy_wh_estimated"] == WEEK_TOTAL["energy_wh_estimated"]
        assert effect["verdict"] in {"better", "neutral", "worse"}

    pending = (await client.get("/api/v1/rule-changes")).json()
    assert [c["measured_effect"] for c in pending] == effects[::-1]

    first = body["rule_changes"][0]["id"]
    await client.post(f"/api/v1/rule-changes/{first}/reject")
    listed = {c["id"]: c for c in (await client.get("/api/v1/rule-changes?status=all")).json()}
    assert listed[first]["measured_effect"] is None


async def test_suggestions_for_different_rooms_approve_one_after_another(client, session):
    rooms = [
        {**lux_suggestion("lux_off_above", 500, 600), "room_code": room} for room in ("AMFI", "LAB")
    ]
    scripted = ScriptedLLM(json.dumps({"suggestions": rooms}, ensure_ascii=False))
    app.dependency_overrides[get_llm_client] = lambda: scripted
    amfi, lab = await suggest(client)

    assert (await client.post(f"/api/v1/rule-changes/{amfi}/approve")).status_code == 200
    pending = {c["id"]: c for c in (await client.get("/api/v1/rule-changes")).json()}
    assert pending[lab]["measured_effect"]["before"]["false_off_count"] == 1
    assert pending[lab]["measured_effect"]["after"]["false_off_count"] == 0
    body = (await client.post(f"/api/v1/rule-changes/{lab}/approve")).json()
    assert body["params"]["by_room"] == {
        "AMFI": {"lux_off_above": 600},
        "LAB": {"lux_off_above": 600},
    }
    comparison = (await client.get("/api/v1/comparison")).json()
    assert comparison["columns"][2]["false_off_count"] == 0

    assert (await client.post(f"/api/v1/rule-changes/{amfi}/revert")).status_code == 409
    assert (await client.post(f"/api/v1/rule-changes/{lab}/revert")).status_code == 200
    assert (await client.post(f"/api/v1/rule-changes/{amfi}/revert")).status_code == 200
    assert (await r05(session)).params == {"lux_on_below": 300, "lux_off_above": 500}
