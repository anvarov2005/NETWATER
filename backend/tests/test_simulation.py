import pytest

def test_simulation_state(client):
    resp = client.get("/api/simulation/state")
    assert resp.status_code == 200
    data = resp.json()
    assert "is_running" in data
    assert "speed_multiplier" in data

def test_simulation_control(client):
    # Set speed
    resp = client.post("/api/simulation/control", json={
        "action": "set_speed",
        "speed_multiplier": 2.0
    })
    assert resp.status_code == 200
    assert resp.json()["speed"] == 2.0

    # Pause
    resp = client.post("/api/simulation/control", json={"action": "pause"})
    assert resp.status_code == 200

    # Resume
    resp = client.post("/api/simulation/control", json={"action": "resume"})
    assert resp.status_code == 200

def test_scenarios_list_and_activate(client):
    resp = client.get("/api/simulation/scenarios")
    assert resp.status_code == 200
    scenarios = resp.json()
    assert len(scenarios) >= 4

    # Activate pipe burst scenario
    resp = client.post("/api/simulation/scenarios/pipe_burst_dma2/activate")
    assert resp.status_code == 200
    assert resp.json()["success"] is True

def test_telemetry_balance_and_export(client):
    resp = client.get("/api/telemetry/balance")
    assert resp.status_code == 200
    data = resp.json()
    assert "total_inflow_m3h" in data
    assert "estimated_loss_m3h" in data

    # Export CSV
    resp = client.get("/api/telemetry/export?format=csv")
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    assert "Device ID" in resp.text
