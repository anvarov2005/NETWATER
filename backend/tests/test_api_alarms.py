import pytest
from backend.app.services.alarm_engine import alarm_engine

def test_api_list_alarms(client):
    resp = client.get("/api/alarms")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)

def test_trigger_and_ack_alarm(client):
    alarm = alarm_engine.trigger_alarm(
        code="TEST_CODE",
        category="hydraulic",
        severity="warning",
        title_uz="Sinov signali",
        title_ru="Тестовый сигнал",
        description_uz="Sinov tavsifi",
        description_ru="Описание теста",
        device_id="FM-01"
    )
    alarm_id = alarm["id"]

    # Acknowledge via API
    resp = client.post(f"/api/alarms/{alarm_id}/acknowledge", json={
        "operator": "TEST_OPERATOR",
        "note": "Acknowledged in test"
    })
    assert resp.status_code == 200
    assert resp.json()["success"] is True

def test_auto_mitigation_api(client):
    resp = client.post("/api/alarms/auto-mitigate", json={
        "action_type": "isolate_burst"
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert "DMA-2" in data["message_ru"]
