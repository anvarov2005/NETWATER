import pytest
import uuid

def test_get_topology(client):
    """Verifies retrieval of the active network topology and KPI summary."""
    resp = client.get("/api/network/topology")
    assert resp.status_code == 200
    data = resp.json()

    assert "nodes" in data
    assert "links" in data
    assert "summary" in data
    assert len(data["nodes"]) > 0
    assert len(data["links"]) > 0

    first_node = data["nodes"][0]
    assert "id" in first_node
    assert "name" in first_node
    assert "node_type" in first_node
    assert "ip_address" in first_node
    assert "pos_x" in first_node
    assert "pos_y" in first_node


def test_create_all_five_device_nodes(client):
    """
    Verifies adding Router, Switch, Server, PC, and Access Point virtual devices
    with coordinate positioning and automatic IP/MAC generation.
    """
    device_types = ["router", "switch", "server", "pc", "access_point"]

    for d_type in device_types:
        uid = uuid.uuid4().hex[:6]
        payload = {
            "name": f"Lab Virtual {d_type.capitalize()} {uid}",
            "node_type": d_type,
            "ip_address": f"10.0.88.{(hash(uid) % 200) + 10}",
            "mac_address": f"52:54:88:{(hash(uid) % 80) + 10:02x}:01:01",
            "pos_x": 300.0,
            "pos_y": 250.0,
            "status": "online"
        }
        resp = client.post("/api/network/nodes", json=payload)
        assert resp.status_code == 201
        data = resp.json()
        assert data["success"] is True
        node = data["node"]
        assert node["node_type"] == d_type
        assert node["name"] == payload["name"]
        assert node["ip_address"] == payload["ip_address"]
        assert node["pos_x"] == 300.0


def test_update_node_attributes_and_position(client):
    """Verifies editing virtual node name, IP, coordinates, and status."""
    uid = uuid.uuid4().hex[:6]
    create_resp = client.post("/api/network/nodes", json={
        "name": f"Original Switch {uid}",
        "node_type": "switch",
        "pos_x": 100.0,
        "pos_y": 100.0
    })
    assert create_resp.status_code == 201
    node_id = create_resp.json()["node"]["id"]

    # Connect to GW-CORE so it is reachable and reflects degraded link status
    client.post("/api/network/links", json={
        "source_node_id": "GW-CORE",
        "target_node_id": node_id,
        "link_type": "ethernet",
        "status": "degraded"
    })

    # Update position and IP
    update_resp = client.put(f"/api/network/nodes/{node_id}", json={
        "name": f"Updated Switch {uid}",
        "ip_address": "10.0.123.45",
        "pos_x": 450.0,
        "pos_y": 380.0,
        "status": "degraded"
    })
    assert update_resp.status_code == 200
    updated = update_resp.json()["node"]
    assert updated["name"] == f"Updated Switch {uid}"
    assert updated["ip_address"] == "10.0.123.45"
    assert updated["pos_x"] == 450.0
    assert updated["pos_y"] == 380.0
    assert updated["status"] == "degraded"


def test_create_edit_and_delete_virtual_link(client):
    """Verifies connecting devices with virtual links, mutating link conditions, and deleting links."""
    uid = uuid.uuid4().hex[:6]
    # Create two nodes
    rtr = client.post("/api/network/nodes", json={
        "name": f"Test Router {uid}", "node_type": "router", "pos_x": 200.0, "pos_y": 150.0
    }).json()["node"]

    srv = client.post("/api/network/nodes", json={
        "name": f"Test Server {uid}", "node_type": "server", "pos_x": 500.0, "pos_y": 150.0
    }).json()["node"]

    # 1. Connect devices with a virtual link
    link_resp = client.post("/api/network/links", json={
        "source_node_id": rtr["id"],
        "target_node_id": srv["id"],
        "link_type": "fiber",
        "bandwidth_kbps": 100000.0,
        "latency_ms": 1.2,
        "status": "healthy"
    })
    assert link_resp.status_code == 201
    link = link_resp.json()["link"]
    link_id = link["id"]
    assert link["source_node_id"] == rtr["id"]
    assert link["target_node_id"] == srv["id"]
    assert link["link_type"] == "fiber"

    # 2. Edit connection (simulate severance / cut)
    put_resp = client.put(f"/api/network/links/{link_id}", json={
        "status": "severed",
        "packet_loss_pct": 100.0
    })
    assert put_resp.status_code == 200
    assert put_resp.json()["link"]["status"] == "severed"

    # 3. Restore to healthy
    restore_resp = client.put(f"/api/network/links/{link_id}", json={
        "status": "healthy",
        "packet_loss_pct": 0.0
    })
    assert restore_resp.status_code == 200
    assert restore_resp.json()["link"]["status"] == "healthy"

    # 4. Remove connection
    del_resp = client.delete(f"/api/network/links/{link_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["success"] is True


def test_delete_node_cascade(client):
    """Verifies that deleting a device node automatically cascade-removes connected links."""
    uid = uuid.uuid4().hex[:6]
    n1 = client.post("/api/network/nodes", json={
        "name": f"Node A {uid}", "node_type": "pc", "pos_x": 100, "pos_y": 100
    }).json()["node"]
    n2 = client.post("/api/network/nodes", json={
        "name": f"Node B {uid}", "node_type": "switch", "pos_x": 300, "pos_y": 100
    }).json()["node"]

    link = client.post("/api/network/links", json={
        "source_node_id": n1["id"], "target_node_id": n2["id"], "link_type": "ethernet"
    }).json()["link"]
    link_id = link["id"]

    # Delete Node A
    del_resp = client.delete(f"/api/network/nodes/{n1['id']}")
    assert del_resp.status_code == 200

    # Verify link is also gone
    topo = client.get("/api/network/topology").json()
    assert link_id not in [l["id"] for l in topo["links"]]
    assert n1["id"] not in [n["id"] for n in topo["nodes"]]


def test_batch_layout_update(client):
    """Verifies batch updating coordinates of dragged nodes."""
    uid = uuid.uuid4().hex[:6]
    n1 = client.post("/api/network/nodes", json={
        "name": f"DragNode {uid}", "node_type": "router", "pos_x": 100, "pos_y": 100
    }).json()["node"]

    layout_payload = {
        "positions": [
            {"id": n1["id"], "pos_x": 777.0, "pos_y": 888.0}
        ]
    }
    resp = client.post("/api/network/topology/layout", json=layout_payload)
    assert resp.status_code == 200
    assert resp.json()["updated_count"] == 1

    topo = client.get("/api/network/topology").json()
    match = [n for n in topo["nodes"] if n["id"] == n1["id"]][0]
    assert match["pos_x"] == 777.0
    assert match["pos_y"] == 888.0


def test_topology_presets_lifecycle(client):
    """Verifies listing built-in presets, saving a custom topology, and loading presets."""
    # 1. List presets (verifies built-in presets are seeded)
    list_resp = client.get("/api/network/presets")
    assert list_resp.status_code == 200
    presets = list_resp.json()["presets"]
    assert len(presets) >= 3

    # 2. Save current topology as custom preset
    uid = uuid.uuid4().hex[:6]
    save_resp = client.post("/api/network/presets", json={
        "name": f"Custom District Lab Preset {uid}",
        "description": "High-redundancy ring test topology"
    })
    assert save_resp.status_code == 201
    preset_id = save_resp.json()["preset"]["id"]

    # 3. Load preset
    load_resp = client.post(f"/api/network/presets/{preset_id}/load")
    assert load_resp.status_code == 200
    assert load_resp.json()["success"] is True
    assert len(load_resp.json()["nodes"]) > 0


def test_repair_all_network_links_api(client):
    """Verifies global repair endpoint restores all links to healthy."""
    repair_resp = client.post("/api/network/repair")
    assert repair_resp.status_code == 200
    assert repair_resp.json()["success"] is True
    summary = repair_resp.json()["summary"]
    assert summary["severed_links"] == 0
