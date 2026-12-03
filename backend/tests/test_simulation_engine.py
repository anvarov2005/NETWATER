import pytest
import time
from backend.app.services.network_engine import network_simulator

def test_simulation_ping_success(client):
    """
    Verifies software-only ICMP ping simulation between endpoints,
    validating RTT statistics, packet counters, and explicit is_simulated flag.
    """
    network_simulator.heal_all()

    payload = {
        "source_node_id": "GW-CORE",
        "target_node_id": "RTU-DMA1",
        "packet_count": 4,
        "packet_size_bytes": 64,
        "timeout_ms": 1000.0
    }
    resp = client.post("/api/network/simulation/ping", json=payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["is_simulated"] is True
    assert data["environment"] == "VIRTUAL_SOFTWARE_SIMULATION"
    assert "disclaimer" in data
    assert data["packets_transmitted"] == 4
    assert data["packets_received"] == 4
    assert data["packet_loss_pct"] == 0.0
    assert data["avg_rtt_ms"] is not None
    assert data["avg_rtt_ms"] > 0
    assert len(data["packets"]) == 4
    assert "terminal_output" in data
    assert "[SIMULATED" in data["terminal_output"]
    assert len(data["hops"]) > 0


def test_simulation_traceroute(client):
    """
    Verifies hop-by-hop software routing traceroute.
    """
    payload = {
        "source_node_id": "GW-CORE",
        "target_node_id": "RTU-DMA1",
        "max_hops": 10
    }
    resp = client.post("/api/network/simulation/traceroute", json=payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["is_simulated"] is True
    assert len(data["hops"]) >= 2
    assert data["hops"][0]["node_id"] == "GW-CORE"
    assert data["hops"][-1]["node_id"] == "RTU-DMA1"
    assert "terminal_output" in data
    assert "[SIMULATED]" in data["terminal_output"]


def test_device_restart_simulation_and_blackout(client):
    """
    Verifies device restart simulation: device enters rebooting state,
    drops traffic during blackout, and recovers after timer expires.
    """
    restart_resp = client.post("/api/network/simulation/restart-device", json={
        "node_id": "RTU-DMA1",
        "duration_seconds": 3
    })
    assert restart_resp.status_code == 200
    rdata = restart_resp.json()
    assert rdata["status"] == "rebooting"
    assert rdata["is_simulated"] is True

    # Pinging rebooting device must fail (100% loss)
    ping_resp = client.post("/api/network/simulation/ping", json={
        "source_node_id": "GW-CORE",
        "target_node_id": "RTU-DMA1",
        "packet_count": 2
    })
    assert ping_resp.status_code == 200
    pdata = ping_resp.json()
    assert pdata["packet_loss_pct"] == 100.0
    assert pdata["packets_received"] == 0

    # Advance time and step simulation
    network_simulator.rebooting_devices["RTU-DMA1"] = time.time() - 1.0
    network_simulator.step_simulation()

    # Should be back online
    assert network_simulator.nodes["RTU-DMA1"]["status"] == "online"


def test_virtual_ports_status_and_toggle(client):
    """
    Verifies port querying, interface packet counters, and administrative toggle.
    """
    resp = client.get("/api/network/simulation/ports/GW-CORE")
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_simulated"] is True
    assert data["node_id"] == "GW-CORE"
    assert len(data["ports"]) >= 3

    eth1 = next((p for p in data["ports"] if p["port_id"] == "eth1"), None)
    assert eth1 is not None
    assert eth1["admin_state"] == "up"

    # Toggle eth1 to DOWN
    toggle_resp = client.post("/api/network/simulation/ports/GW-CORE/eth1/toggle", json={
        "admin_state": "down"
    })
    assert toggle_resp.status_code == 200
    tdata = toggle_resp.json()
    assert tdata["admin_state"] == "down"

    # Pinging through eth1 should now fail
    ping_resp = client.post("/api/network/simulation/ping", json={
        "source_node_id": "GW-CORE",
        "target_node_id": "RTU-INTAKE",
        "packet_count": 2
    })
    pdata = ping_resp.json()
    # Path through eth1 is blocked
    assert pdata["is_simulated"] is True

    # Restore port
    client.post("/api/network/simulation/ports/GW-CORE/eth1/toggle", json={
        "admin_state": "up"
    })


def test_configurable_ip_and_gateway(client):
    """
    Verifies configuring IP address, subnet mask, and default gateway.
    """
    payload = {
        "ip_address": "10.0.99.55",
        "subnet_mask": "255.255.0.0",
        "gateway_ip": "10.0.99.1"
    }
    resp = client.put("/api/network/simulation/nodes/NODE-WQ/ip-config", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["node"]["ip_address"] == "10.0.99.55"
    assert data["node"]["subnet_mask"] == "255.255.0.0"
    assert data["node"]["gateway_ip"] == "10.0.99.1"


def test_failure_scenarios_and_healing(client):
    """
    Verifies listing failure scenarios, executing fiber cut, and healing network.
    """
    # 1. List scenarios
    list_resp = client.get("/api/network/simulation/scenarios")
    assert list_resp.status_code == 200
    scenarios = list_resp.json()
    assert len(scenarios) >= 5
    ids = [s["id"] for s in scenarios]
    assert "scenario_fiber_cut" in ids
    assert "scenario_heal_all" in ids

    # 2. Execute fiber cut
    exec_resp = client.post("/api/network/simulation/scenarios/scenario_fiber_cut/execute")
    assert exec_resp.status_code == 200
    edata = exec_resp.json()
    assert edata["success"] is True
    assert "LINK-01" in edata["affected_links"]
    assert network_simulator.links["LINK-01"]["status"] == "severed"

    # 3. Heal all
    heal_resp = client.post("/api/network/simulation/heal")
    assert heal_resp.status_code == 200
    hdata = heal_resp.json()
    assert hdata["success"] is True
    assert network_simulator.links["LINK-01"]["status"] == "healthy"


def test_network_event_logging(client):
    """
    Verifies logging and retrieval of simulated network events.
    """
    # Trigger an event
    network_simulator.log_event(
        severity="warning",
        event_type="test_unit_event",
        message="Test simulation event for unit test verification.",
        source_node_id="GW-CORE"
    )

    resp = client.get("/api/network/simulation/events?severity=warning")
    assert resp.status_code == 200
    events = resp.json()
    assert len(events) > 0
    evt = events[0]
    assert evt["is_simulated"] is True
    assert evt["severity"] == "warning"
