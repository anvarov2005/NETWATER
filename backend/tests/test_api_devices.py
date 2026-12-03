import pytest

def test_api_list_devices(client):
    resp = client.get("/api/devices")
    assert resp.status_code == 200
    devices = resp.json()
    assert len(devices) > 0
    dev_ids = [d["id"] for d in devices]
    assert "FM-01" in dev_ids

def test_api_device_detail(client):
    resp = client.get("/api/devices/VLV-01")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == "VLV-01"
    assert data["device_type"] == "valve"

def test_api_device_control(client):
    resp = client.post("/api/devices/VLV-02/control", json={
        "action": "throttle",
        "value": 50.0,
        "reason": "Flow throttling test"
    })
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert resp.json()["device"]["percent_open"] == 50.0

def test_api_device_not_found(client):
    resp = client.get("/api/devices/NON_EXISTENT_ID")
    assert resp.status_code == 404
