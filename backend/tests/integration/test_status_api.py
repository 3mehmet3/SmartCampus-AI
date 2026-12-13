"""Read APIs (plan §2.5) and the dashboard mount, against real PostgreSQL."""

from datetime import timedelta

from app.main import TITLE
from simulator.maket import CLASSIC, CURRENT, INITIAL
from tests.integration.test_ingest import T0, packet, post


async def test_rooms_lists_four_rooms(client):
    await post(client, packet(T0))
    rooms = {r["room_code"]: r for r in (await client.get("/api/v1/rooms")).json()}

    assert list(rooms) == ["AMFI", "SINIF", "LAB", "KORIDOR"]
    amfi = rooms["AMFI"]
    assert (amfi["mode"], amfi["in_lecture"], amfi["lux"]) == ("smart", False, 120)
    assert amfi["occupancy"] == {"state": "occupied", "since": T0.isoformat()}
    assert [(d["code"], d["device_type"], d["desired_state"]) for d in amfi["devices"]] == [
        ("AMFI-FAN-1", "fan", "off"),
        ("AMFI-LED-1", "light", "on"),
    ]
    assert set(amfi["devices"][0]) == {"code", "device_type", "desired_state", "reported_state"}
    assert rooms["KORIDOR"]["occupancy"] == {"state": "unknown", "since": None}
    assert rooms["KORIDOR"]["lux"] is None


async def test_decisions_limit(client):
    await post(client, packet(T0))
    await post(client, packet(T0 + timedelta(seconds=10), room="SINIF"))

    both = (await client.get("/api/v1/decisions")).json()
    [latest] = (await client.get("/api/v1/decisions", params={"limit": 1})).json()

    assert [d["room_code"] for d in both] == ["SINIF", "AMFI"]
    assert latest == both[0]
    assert set(latest) == {
        "id", "evaluated_at", "room_code", "device_code", "action", "rule_code", "executed",
        "suppressed_by",
    }
    assert (latest["device_code"], latest["action"], latest["rule_code"]) == (
        "SINIF-LED-1", "turn_on", "R05",
    )
    assert (await client.get("/api/v1/decisions", params={"limit": 0})).status_code == 422


async def test_metrics_live_has_null_false_off(client):
    await post(client, packet(T0))
    end = T0 + timedelta(minutes=10)
    report = (
        await client.get(
            "/api/v1/metrics", params={"from": T0.isoformat(), "to": end.isoformat()}
        )
    ).json()

    assert (report["source"], report["scenario"], report["seed"]) == ("live", None, None)
    assert report["total"]["false_off_count"] is None
    assert report["rooms"]["AMFI"]["energy_wh_estimated"] == round(2.33 * 10 / 60, 2)
    assert report["rooms"]["KORIDOR"]["energy_wh_estimated"] == 0
    assert report["rule_versions"] == {"R01": 1, "R07": 1, "R05": 1, "R06": 1}


async def test_comparison_has_three_columns(client):
    report = (await client.get("/api/v1/comparison")).json()

    assert (report["source"], report["scenario"], report["seed"]) == ("simulation", "maket", 0)
    labels = [c["label"] for c in report["columns"]]
    assert labels == [CLASSIC, INITIAL, CURRENT]
    classic, before, after = report["columns"]
    assert classic["savings_pct"] is None
    assert before == {**after, "label": INITIAL}


async def test_dashboard_served_at_root(client):
    response = await client.get("/")
    assert response.status_code == 200
    assert f"<title>{TITLE}</title>" in response.text
