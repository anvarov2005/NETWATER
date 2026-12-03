import pytest
import uuid

def test_list_network_devices(client):
    """Verifies retrieval of virtual network devices with type and status breakdowns."""
    resp = client.get("/api/network-infra/devices")
    assert resp.status_code == 200
    data = resp.json()

    assert "devices" in data
    assert "count" in data
    assert "stats" in data
    assert data["count"] > 0
    assert data["stats"]["total"] >= data["count"]

    first_dev = data["devices"][0]
    assert "id" in first_dev
    assert "name" in first_dev
    assert "device_type" in first_dev
    assert "management_ip" in first_dev
    assert "mac_address" in first_dev
    assert "status" in first_dev
    assert "port_count" in first_dev
    assert "interfaces" in first_dev


def test_filter_network_devices_by_type(client):
    """Verifies filtering by all 5 canonical device types."""
    types = ["router", "switch", "server", "pc", "access_point"]
    for d_type in types:
        resp = client.get(f"/api/network-infra/devices?device_type={d_type}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] > 0
        for dev in data["devices"]:
            assert dev["device_type"] == d_type


def test_filter_network_devices_by_status(client):
    """Verifies filtering by status (online, offline, etc.)."""
    resp = client.get("/api/network-infra/devices?status=online")
    assert resp.status_code == 200
    data = resp.json()
    for dev in data["devices"]:
        assert dev["status"] == "online"


def test_search_network_devices(client):
    """Verifies case-insensitive search by keyword."""
    resp = client.get("/api/network-infra/devices?search=Core")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] > 0
    for dev in data["devices"]:
        content_str = (dev["id"] + dev["name"] + (dev["model"] or "") + (dev["location"] or "")).lower()
        assert "core" in content_str


def test_get_device_detail(client):
    """Verifies retrieval of a single device's detail, interfaces, and events."""
    resp = client.get("/api/network-infra/devices/NET-CORE-RTR01")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == "NET-CORE-RTR01"
    assert data["device_type"] == "router"
    assert "configuration" in data
    assert "interfaces" in data
    assert "events" in data
    assert len(data["interfaces"]) > 0


def test_create_and_delete_all_five_device_types(client):
    """
    Verifies creation, interface auto-provisioning, configuration template generation,
    and deletion across all 5 device types: router, switch, server, pc, access_point.
    """
    types = ["router", "switch", "server", "pc", "access_point"]

    for d_type in types:
        uid = uuid.uuid4().hex[:6]
        ip_b = int(uid[:2], 16) % 200 + 10
        ip_c = int(uid[2:4], 16) % 200 + 10
        create_payload = {
            "name": f"Test Virtual {d_type.capitalize()} {uid}",
            "device_type": d_type,
            "model": f"Virtual {d_type.upper()} Industrial Unit",
            "management_ip": f"172.30.{ip_b}.{ip_c}",
            "mac_address": f"52:54:{uid[:2]}:{uid[2:4]}:{uid[4:6]}:01",
            "port_count": 4,
            "location": "Virtual Test Bench Rack",
            "status": "online"
        }

        # 1. Create
        create_resp = client.post("/api/network-infra/devices", json=create_payload)
        assert create_resp.status_code == 201
        created_dev = create_resp.json()["device"]
        dev_id = created_dev["id"]
        assert dev_id.startswith("NET-")
        assert created_dev["device_type"] == d_type

        # 2. Verify detail and auto-provisioned interfaces
        detail_resp = client.get(f"/api/network-infra/devices/{dev_id}")
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert len(detail["interfaces"]) == 4
        assert detail["configuration"] != ""
        assert detail["management_ip"] == create_payload["management_ip"]

        # 3. Update configuration
        new_config = f"# Custom updated configuration for {dev_id}\nstatus=verified\n"
        cfg_resp = client.put(f"/api/network-infra/devices/{dev_id}/configuration", json={
            "configuration": new_config
        })
        assert cfg_resp.status_code == 200
        assert cfg_resp.json()["configuration"] == new_config

        # 4. Check device event history
        ev_resp = client.get(f"/api/network-infra/devices/{dev_id}/events")
        assert ev_resp.status_code == 200
        assert ev_resp.json()["count"] >= 2  # Created + Config Updated

        # 5. Delete device
        del_resp = client.delete(f"/api/network-infra/devices/{dev_id}")
        assert del_resp.status_code == 200

        # 6. Verify 404 after deletion
        assert client.get(f"/api/network-infra/devices/{dev_id}").status_code == 404


def test_create_device_invalid_type(client):
    """Verifies that unsupported device types are rejected with 400 Bad Request."""
    resp = client.post("/api/network-infra/devices", json={
        "name": "Invalid Appliance",
        "device_type": "quantum_satellite_transceiver"
    })
    assert resp.status_code == 400


def test_update_device_attributes(client):
    """Verifies updating device name, status, and management IP."""
    uid = uuid.uuid4().hex[:6]
    create_resp = client.post("/api/network-infra/devices", json={
        "name": f"Pre-Update Device {uid}",
        "device_type": "switch",
        "status": "online"
    })
    assert create_resp.status_code == 201
    dev_id = create_resp.json()["device"]["id"]

    try:
        update_resp = client.put(f"/api/network-infra/devices/{dev_id}", json={
            "name": f"Post-Update Switch {uid}",
            "status": "maintenance",
            "management_ip": "10.0.77.77"
        })
        assert update_resp.status_code == 200
        updated = update_resp.json()["device"]
        assert updated["name"] == f"Post-Update Switch {uid}"
        assert updated["status"] == "maintenance"
        assert updated["management_ip"] == "10.0.77.77"
    finally:
        client.delete(f"/api/network-infra/devices/{dev_id}")


def test_rbac_viewer_blocked_from_mutating_network_devices(unauthenticated_client):
    """Verifies that Viewers cannot create, edit, or delete network devices (403 Forbidden)."""
    # 1. Login as viewer
    login_resp = unauthenticated_client.post("/api/auth/login", json={
        "username": "viewer",
        "password": "Viewer2026!"
    })
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    viewer_headers = {"Authorization": f"Bearer {token}"}

    # Viewer can read devices -> 200 OK
    get_resp = unauthenticated_client.get("/api/network-infra/devices", headers=viewer_headers)
    assert get_resp.status_code == 200

    # Viewer tries to create device -> 403 Forbidden
    post_resp = unauthenticated_client.post("/api/network-infra/devices", json={
        "name": "Unauthorized Router",
        "device_type": "router"
    }, headers=viewer_headers)
    assert post_resp.status_code == 403

    # Viewer tries to delete device -> 403 Forbidden
    del_resp = unauthenticated_client.delete("/api/network-infra/devices/NET-CORE-RTR01", headers=viewer_headers)
    assert del_resp.status_code == 403
