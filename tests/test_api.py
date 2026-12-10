"""Smoke and behavior tests for FastAPI REST endpoints and WebSocket stream."""

from fastapi.testclient import TestClient

from coldtwin.api import app

client = TestClient(app)


def test_network_predictions_and_reset_flow() -> None:
    res_reset = client.post("/demo/reset")
    assert res_reset.status_code == 200
    data = res_reset.json()
    assert data["is_simulated"] is True
    assert len(data["nodes"]) == 8
    assert len(data["consignments"]) == 5
    assert all(c["gauge_status"] == "green" for c in data["consignments"])

    res_net = client.get("/network")
    assert res_net.status_code == 200
    assert res_net.json()["sim_time_min"] == 0.0

    res_pred = client.get("/predictions")
    assert res_pred.status_code == 200
    preds = res_pred.json()["predictions"]
    assert len(preds) == 5
    assert all(0.0 <= p["predicted_tte_min"] <= 240.0 for p in preds)


def test_demo_disruption_whatif_recommendations_and_approve() -> None:
    start_res = client.post("/demo/start")
    assert start_res.status_code == 200
    assert start_res.json()["demo_mode"] is True
    assert all(c["gauge_status"] == "green" for c in start_res.json()["consignments"])

    # Trigger scripted washout (R07) + heatwave (area_east) -> 2 consignments turn red
    disrupt_res = client.post("/demo/disrupt")
    assert disrupt_res.status_code == 200
    red_cons = [
        c["id"]
        for c in disrupt_res.json()["consignments"]
        if c["gauge_status"] == "red"
    ]
    assert len(red_cons) == 2
    assert set(red_cons) == {"CON_03", "CON_05"}

    # What-if compares reroute vs transfer_to_hub without mutating live sim
    before_time = disrupt_res.json()["sim_time_min"]
    whatif_res = client.post(
        "/whatif",
        json={
            "actions": [
                {"action_type": "reroute", "target_consignment_id": "CON_05"},
                {
                    "action_type": "transfer_to_hub",
                    "target_consignment_id": "CON_03",
                    "hub_id": "HUB_02",
                },
            ]
        },
    )
    assert whatif_res.status_code == 200
    whatif_data = whatif_res.json()
    assert len(whatif_data["comparisons"]) == 2
    assert client.get("/network").json()["sim_time_min"] == before_time

    # Recommendations should rank dose-saving actions
    rec_res = client.get("/recommendations")
    assert rec_res.status_code == 200
    recs = rec_res.json()["recommendations"]
    assert len(recs) >= 1
    top_action = recs[0]["action"]
    assert recs[0]["doses_saved"] > 0

    # Approve top action and check agent explain works
    app_res = client.post("/approve", json=top_action)
    assert app_res.status_code == 200

    agent_res = client.post("/agent/explain", json={})
    assert agent_res.status_code == 200
    assert "explanation" in agent_res.json()
    assert "field_message" in agent_res.json()


def test_scenario_injection_control_and_websocket() -> None:
    client.post("/demo/reset")
    ctrl_res = client.post("/sim/control", json={"running": False, "speed_multiplier": 4.0})
    assert ctrl_res.status_code == 200
    assert ctrl_res.json()["speed_multiplier"] == 4.0

    scen_res = client.post(
        "/scenario",
        json={"type": "hub_power_failure", "target": "HUB_01", "severity": 1.0, "duration": 60.0},
    )
    assert scen_res.status_code == 200
    hub1 = next(n for n in scen_res.json()["nodes"] if n["id"] == "HUB_01")
    assert hub1["cold_store_active"] is False

    with client.websocket_connect("/ws") as ws:
        msg = ws.receive_json()
        assert msg["is_simulated"] is True
        assert "consignments" in msg
        assert "metrics" in msg
