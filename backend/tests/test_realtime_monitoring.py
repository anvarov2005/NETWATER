"""
Comprehensive Test Suite for NETWATER Real-Time Monitoring Architecture
STRICTLY SOFTWARE-BASED (NO EXTERNAL CLOUD SERVICES REQUIRED).

Verifies:
- WebSocket connection and live telemetry updates
- Live dashboard statistics
- Live virtual sensor readings
- Live network simulation status
- Real-time alerts delivery
- Multiple concurrent browser clients synchronization
- Safe handling of disconnected clients
- Alert acknowledgment across clients
- Alert resolution across clients
- Latency ping-pong & connection health monitoring
"""

import json
import pytest
from datetime import datetime, timezone
from starlette.testclient import TestClient

from backend.app.main import app
from backend.app.api.websocket import manager, build_telemetry_packet
from backend.app.services.leak_detection_engine import leak_detection_engine
from backend.app.database import SessionLocal
from backend.app.models.reading import WaterAlert


def test_build_telemetry_packet_structure():
    """
    Verifies that build_telemetry_packet() returns all required real-time blocks:
    - dashboard stats
    - virtual sensor readings
    - network simulation status
    - alarms and water alerts
    - connection status
    """
    packet = build_telemetry_packet()

    assert packet["type"] == "telemetry_update"
    assert "timestamp" in packet
    assert "simulated_time" in packet

    # 1. Dashboard statistics
    dashboard = packet["dashboard"]
    assert "inflow_rate_m3h" in dashboard
    assert "total_building_consumption_m3" in dashboard
    assert "average_pressure_bar" in dashboard
    assert "active_meters_count" in dashboard
    assert "online_meters_count" in dashboard
    assert "active_alerts_count" in dashboard
    assert "suspected_leaks_count" in dashboard
    assert "network_health_pct" in dashboard

    # 2. Virtual sensor readings
    sensors = packet["virtual_sensors"]
    assert isinstance(sensors, list)
    assert len(sensors) > 0
    first_meter = sensors[0]
    assert "meter_id" in first_meter
    assert "flow_rate_lpm" in first_meter
    assert "pressure_bar" in first_meter
    assert "consumption_m3" in first_meter
    assert "status" in first_meter
    assert "communication_status" in first_meter

    # 3. Network simulation status
    net_status = packet["network_status"]
    assert "is_running" in net_status
    assert "summary" in net_status
    assert "nodes_count" in net_status
    assert "average_latency_ms" in net_status
    assert "packet_loss_pct" in net_status
    assert "throughput_mbps" in net_status

    # 4. Connection status
    conn = packet["connection_status"]
    assert "connected_clients" in conn
    assert "server_time" in conn
    assert conn["is_healthy"] is True


def test_websocket_single_client_connect_and_snapshot():
    """
    Verifies single client WebSocket connection and immediate telemetry snapshot.
    """
    with TestClient(app) as client:
        with client.websocket_connect("/ws/telemetry") as websocket:
            raw_data = websocket.receive_text()
            data = json.loads(raw_data)

            assert data["type"] == "telemetry_update"
            assert "dashboard" in data
            assert "virtual_sensors" in data
            assert "network_status" in data
            assert data["connection_status"]["connected_clients"] >= 1


def test_websocket_ping_pong_latency():
    """
    Verifies ping-pong latency checking mechanism for connection status monitoring.
    """
    with TestClient(app) as client:
        with client.websocket_connect("/ws/telemetry") as websocket:
            # Consume initial snapshot
            websocket.receive_text()

            # Send ping
            client_time = 1700000000000
            websocket.send_text(json.dumps({
                "action": "ping",
                "client_time": client_time
            }))

            # Receive pong
            resp = json.loads(websocket.receive_text())
            assert resp["type"] == "pong"
            assert resp["client_time"] == client_time
            assert "server_time" in resp
            assert "connected_clients" in resp


def test_websocket_request_snapshot():
    """
    Verifies that a client can explicitly request a fresh telemetry snapshot.
    """
    with TestClient(app) as client:
        with client.websocket_connect("/ws/telemetry") as websocket:
            # Initial snapshot
            websocket.receive_text()

            # Request fresh snapshot
            websocket.send_text(json.dumps({"action": "request_snapshot"}))
            resp = json.loads(websocket.receive_text())
            assert resp["type"] == "telemetry_update"
            assert "dashboard" in resp
            assert "virtual_sensors" in resp


def _receive_matching_event(ws, expected_type, max_reads=10):
    """Helper to read websocket frames until the expected event type arrives, ignoring heartbeats."""
    for _ in range(max_reads):
        raw = ws.receive_text()
        data = json.loads(raw)
        if data.get("type") == expected_type:
            return data
    raise AssertionError(f"Expected event of type '{expected_type}' was not received within {max_reads} frames.")


def test_websocket_multiple_concurrent_clients_and_disconnect():
    """
    Verifies that multiple browser clients receive consistent broadcasts,
    and disconnected clients are cleaned up safely without affecting peers.
    """
    with TestClient(app) as client:
        with client.websocket_connect("/ws/telemetry") as ws1:
            ws1.receive_text()  # initial packet
            assert manager.get_client_count() >= 1

            with client.websocket_connect("/ws/telemetry") as ws2:
                ws2.receive_text()  # initial packet
                assert manager.get_client_count() >= 2

                # Broadcast a message to all active clients
                test_event = {"type": "test_broadcast", "data": "multi_client_sync"}
                manager.broadcast_sync(test_event)

                # Both ws1 and ws2 receive the message with identical sequence number
                msg1 = _receive_matching_event(ws1, "test_broadcast")
                msg2 = _receive_matching_event(ws2, "test_broadcast")

                assert msg1["type"] == "test_broadcast"
                assert msg2["type"] == "test_broadcast"
                assert msg1["seq"] == msg2["seq"]

            # ws2 is now closed (disconnected)
            # Send another broadcast to ws1 to verify ws2 was safely discarded
            manager.broadcast_sync({"type": "post_disconnect_test"})
            msg_ws1 = _receive_matching_event(ws1, "post_disconnect_test")
            assert msg_ws1["type"] == "post_disconnect_test"


def test_realtime_alert_acknowledgment_and_resolution_over_ws():
    """
    Verifies real-time alert acknowledgment and resolution over WebSocket,
    ensuring all connected browser clients receive notification of the action.
    """
    # 1. Create a sample alert in DB
    db = SessionLocal()
    try:
        new_alert = WaterAlert(
            meter_id=None,
            building_id="BLD-01",
            apartment_number="205",
            floor_number=2,
            alert_type="continuous_flow",
            severity="Warning",
            title_uz="Shubhali sizib chiqish: Uzluksiz oqim",
            title_ru="Подозрение на утечку: Непрерывный поток",
            measured_values=json.dumps({"flow_rate_lpm": 3.8}),
            recommended_action="Inspect toilet flapper valve",
            is_suspected_leak=True,
            is_acknowledged=False,
            is_resolved=False,
            timestamp=datetime.now(timezone.utc)
        )
        db.add(new_alert)
        db.commit()
        db.refresh(new_alert)
        test_alert_id = new_alert.id
    finally:
        db.close()

    with TestClient(app) as client:
        with client.websocket_connect("/ws/telemetry") as ws_listener:
            ws_listener.receive_text()  # initial packet

            # 2. Acknowledge alert via websocket
            ws_listener.send_text(json.dumps({
                "action": "acknowledge_alert",
                "alert_id": test_alert_id,
                "operator": "Operator Alisher",
                "note": "Checked via inspection"
            }))

            ack_msg = _receive_matching_event(ws_listener, "alert_acknowledged")
            assert ack_msg["type"] == "alert_acknowledged"
            assert ack_msg["alert_id"] == test_alert_id
            assert ack_msg["operator"] == "Operator Alisher"

            # 3. Resolve alert via websocket
            ws_listener.send_text(json.dumps({
                "action": "resolve_alert",
                "alert_id": test_alert_id,
                "operator": "Operator Alisher",
                "note": "Replaced valve seal"
            }))

            res_msg = _receive_matching_event(ws_listener, "alert_resolved")
            assert res_msg["type"] == "alert_resolved"
            assert res_msg["alert_id"] == test_alert_id


def test_rest_api_acknowledgment_triggers_websocket_event():
    """
    Verifies that acknowledging an alert via REST API immediately
    broadcasts an alert_acknowledged event to WebSocket clients.
    """
    db = SessionLocal()
    try:
        new_alert = WaterAlert(
            meter_id=None,
            building_id="BLD-01",
            apartment_number="302",
            floor_number=3,
            alert_type="nighttime_consumption",
            severity="Warning",
            title_uz="Shubhali sizib chiqish: Tungi sarf",
            title_ru="Подозрение на утечку: Ночной расход",
            measured_values=json.dumps({"flow_rate_lpm": 2.2}),
            recommended_action="Inspect plumbing fixtures",
            is_suspected_leak=True,
            is_acknowledged=False,
            is_resolved=False,
            timestamp=datetime.now(timezone.utc)
        )
        db.add(new_alert)
        db.commit()
        db.refresh(new_alert)
        test_alert_id = new_alert.id
    finally:
        db.close()

    with TestClient(app) as client:
        # Connect client to WebSocket
        with client.websocket_connect("/ws/telemetry") as ws:
            ws.receive_text()  # initial snapshot

            # Send HTTP POST to acknowledge alert
            from backend.app.services.security import create_access_token
            token = create_access_token(1, "admin", "admin", ["*"])
            resp = client.post(
                f"/api/leak-detection/alerts/{test_alert_id}/acknowledge",
                headers={"Authorization": f"Bearer {token}"},
                json={"operator": "Lead Operator", "note": "Verified"}
            )
            assert resp.status_code == 200

            # WebSocket client must receive alert_acknowledged event
            ws_event = _receive_matching_event(ws, "alert_acknowledged")
            assert ws_event["type"] == "alert_acknowledged"
            assert ws_event["alert_id"] == test_alert_id
            assert ws_event["operator"] == "admin"


def test_notification_center_frontend_components(client):
    """
    Verifies that the Notification Center bell icon, badge counter,
    and dropdown drawer are properly rendered in the frontend shell.
    """
    resp = client.get("/")
    assert resp.status_code == 200
    content = resp.text

    assert 'id="btn-notification-bell"' in content
    assert 'id="notification-badge"' in content
    assert 'id="notification-center-dropdown"' in content
    assert 'id="notification-items-list"' in content
    assert 'id="btn-mark-all-read"' in content
    assert 'id="ws-status-indicator"' in content

    # Verify WebSocket script is included
    assert 'src="/static/js/websocket.js"' in content

    # Verify CSS component rules
    css_resp = client.get("/static/css/components.css")
    assert css_resp.status_code == 200
    assert ".notification-center-container" in css_resp.text
    assert ".notification-dropdown" in css_resp.text
    assert ".status-dot.online" in css_resp.text
    assert ".status-dot.reconnecting" in css_resp.text
    assert ".status-dot.offline" in css_resp.text
