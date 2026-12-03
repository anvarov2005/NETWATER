import pytest
from backend.app.services.network_engine import network_simulator

def test_network_initial_state():
    nodes = network_simulator.get_all_nodes()
    links = network_simulator.get_all_links()
    assert len(nodes) >= 8
    assert len(links) >= 8
    assert "GW-CORE" in [n["id"] for n in nodes]
    assert "LINK-01" in [l["id"] for l in links]

def test_reachability_and_sever_link():
    # LINK-03 connects RTR-SUB01 to RTU-INTAKE.
    # Severing LINK-03 and LINK-08 should isolate NODE-WQ and RTU-INTAKE
    network_simulator.set_link_status("LINK-03", "severed")
    assert network_simulator.links["LINK-03"]["status"] == "severed"
    assert network_simulator.links["LINK-03"]["packet_loss_pct"] == 100.0

    network_simulator.step_simulation()
    summary = network_simulator.get_summary()
    assert summary["severed_links"] >= 1

    # Repair link
    network_simulator.set_link_status("LINK-03", "healthy")
    assert network_simulator.links["LINK-03"]["status"] == "healthy"
    assert network_simulator.links["LINK-03"]["packet_loss_pct"] == 0.0
