import pytest
from backend.app.services.optical_service import (
    calculate_optical_budget,
    optical_service
)
from backend.app.database import SessionLocal
from backend.app.models.subscriber_access import OpticalOlt, OpticalPonPort, OpticalOnu
from backend.app.models.subscriber import Subscriber


def test_optical_budget_math():
    """
    Verifies pure ODN optical link budget calculations, splitter insertion losses,
    distance attenuation, and ITU-T G.984 GPON signal classification.
    """
    # 1:32 Split, 2.5 km distance, Class C+ (+4.5 dBm Tx)
    # Splitter loss: 17.1 dB, Distance: 2.5 * 0.35 = 0.88 dB, Connectors: 1.5 dB -> Total loss = 19.48 dB
    # Rx Power = 4.5 - 19.48 = -14.98 dBm (Optimal)
    b1 = calculate_optical_budget(tx_power_dbm=4.5, distance_km=2.5, splitter_ratio="1:32")
    assert b1["is_simulated"] is True
    assert b1["splitter_loss_db"] == 17.1
    assert b1["fiber_run_loss_db"] == 0.88
    assert b1["connector_loss_db"] == 1.5
    assert b1["signal_health"] == "optimal"
    assert b1["rx_optical_power_dbm"] > -24.0

    # 1:64 Split, 14.0 km distance, Class B+ (+3.2 dBm Tx)
    # Splitter loss: 20.5 dB, Distance: 14 * 0.35 = 4.9 dB, Connectors: 1.5 dB -> Total loss = 26.9 dB
    # Rx Power = 3.2 - 26.9 = -23.7 dBm (Marginal or Critical depending on Tx)
    b2 = calculate_optical_budget(tx_power_dbm=3.0, distance_km=15.0, splitter_ratio="1:64")
    assert b2["splitter_loss_db"] == 20.5
    assert b2["fiber_run_loss_db"] == 5.25
    assert b2["rx_optical_power_dbm"] <= -24.0

    # High attenuation fault (macro-bend +12 dB)
    b3 = calculate_optical_budget(tx_power_dbm=4.5, distance_km=5.0, splitter_ratio="1:32", added_attenuation_db=12.0)
    assert b3["added_attenuation_db"] == 12.0
    assert b3["signal_health"] in ("marginal", "critical", "los")


def test_api_access_summary(client):
    """
    Verifies summary KPI endpoint returning OLT, PON port, and ONU stats.
    """
    resp = client.get("/api/access/summary")
    assert resp.status_code == 200
    data = resp.json()

    assert data["is_simulated"] is True
    assert "disclaimer" in data
    assert "VIRTUAL ACCESS SIMULATION" in data["disclaimer"]
    assert data["total_olts"] >= 2
    assert data["online_olts"] >= 2
    assert data["total_pon_ports"] >= 6
    assert data["total_onus"] >= 8
    assert data["total_pon_capacity"] > 0
    assert "signal_distribution" in data
    assert data["signal_distribution"]["optimal"] > 0


def test_api_calculate_budget(client):
    """
    Verifies standalone budget calculation endpoint.
    """
    resp = client.post("/api/access/calculate-budget", json={
        "tx_power_dbm": 4.5,
        "distance_km": 3.0,
        "splitter_ratio": "1:32",
        "added_attenuation_db": 0.0
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_simulated"] is True
    assert data["splitter_loss_db"] == 17.1
    assert "signal_health" in data


def test_api_olts_lifecycle(client):
    """
    Verifies full lifecycle of Virtual OLT devices: list, create, update, delete.
    """
    # List OLTs
    resp = client.get("/api/access/olts")
    assert resp.status_code == 200
    olts = resp.json()
    assert len(olts) >= 2
    core_olt = next(o for o in olts if o["id"] == "olt-dma1-core")
    assert core_olt["vendor"] == "Huawei"
    assert len(core_olt["pon_ports"]) >= 4

    # Create new OLT
    new_olt_payload = {
        "name": "OLT-DISTRICT-TEST",
        "model": "Nokia 7360 ISAM FX",
        "vendor": "Nokia",
        "management_ip": "10.0.9.1",
        "mac_address": "52:54:00:99:01:01",
        "location": "North Reservoir Substation",
        "district": "DMA-3 Residential",
        "total_pon_ports": 8,
        "uplink_bandwidth_gbps": 10.0
    }
    create_resp = client.post("/api/access/olts", json=new_olt_payload)
    assert create_resp.status_code == 201
    created_olt = create_resp.json()
    assert created_olt["name"] == "OLT-DISTRICT-TEST"
    assert len(created_olt["pon_ports"]) == 4  # Initialized with 4 default ports
    test_olt_id = created_olt["id"]

    # Update OLT
    update_resp = client.put(f"/api/access/olts/{test_olt_id}", json={
        "name": "OLT-DISTRICT-TEST-RENAMED",
        "district": "DMA-3 Residential North"
    })
    assert update_resp.status_code == 200
    assert update_resp.json()["name"] == "OLT-DISTRICT-TEST-RENAMED"

    # Add extra PON port to this OLT
    port_resp = client.post(f"/api/access/olts/{test_olt_id}/ports", json={
        "port_number": "PON 1/5",
        "transceiver_class": "Class C+",
        "tx_optical_power_dbm": 4.5,
        "max_split_ratio": 64
    })
    assert port_resp.status_code == 201
    assert port_resp.json()["port_number"] == "PON 1/5"

    # Delete OLT
    del_resp = client.delete(f"/api/access/olts/{test_olt_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["success"] is True


def test_api_pon_port_toggle_and_cascade(client):
    """
    Verifies that shutting down a PON port cascades to all attached ONUs,
    turning them offline and dropping optical signal to LOS (-45 dBm).
    """
    target_port_id = "olt-dma1-core-pon1"

    # Toggle DOWN
    down_resp = client.post(f"/api/access/ports/{target_port_id}/toggle?admin_state=down")
    assert down_resp.status_code == 200
    d_data = down_resp.json()
    assert d_data["admin_state"] == "down"
    assert d_data["affected_onus_count"] >= 1

    # Check attached ONU
    onu_resp = client.get("/api/access/onus/onu-b1-apt101")
    assert onu_resp.status_code == 200
    assert onu_resp.json()["status"] == "offline"
    assert onu_resp.json()["rx_optical_power_dbm"] == -45.0

    # Toggle back UP
    up_resp = client.post(f"/api/access/ports/{target_port_id}/toggle?admin_state=up")
    assert up_resp.status_code == 200
    assert up_resp.json()["admin_state"] == "up"

    # ONU returns online with restored optical signal
    onu_restored = client.get("/api/access/onus/onu-b1-apt101")
    assert onu_restored.status_code == 200
    assert onu_restored.json()["status"] == "online"
    assert onu_restored.json()["rx_optical_power_dbm"] > -24.0


def test_api_onu_lifecycle_and_validation(client):
    """
    Verifies ONU registration, duplicate rejection, and updating.
    """
    # Duplicate serial rejection
    dup_resp = client.post("/api/access/onus", json={
        "serial_number": "HWTC-7F41A101",
        "name": "Duplicate Test",
        "olt_id": "olt-dma1-core",
        "pon_port_id": "olt-dma1-core-pon1",
        "fiber_distance_km": 2.0
    })
    assert dup_resp.status_code == 400
    assert "already registered" in dup_resp.json()["detail"]

    # Register new valid ONU
    test_serial = "HWTC-9999TEST"
    reg_resp = client.post("/api/access/onus", json={
        "serial_number": test_serial,
        "loid": "loid-test-9999",
        "name": "ONT-TowerA-Penthouse",
        "model": "EchoLife EG8145V5 GPON ONT",
        "olt_id": "olt-dma1-core",
        "pon_port_id": "olt-dma1-core-pon1",
        "fiber_distance_km": 3.2,
        "splitter_ratio": "1:32"
    })
    assert reg_resp.status_code == 201
    onu_data = reg_resp.json()
    assert onu_data["serial_number"] == test_serial
    assert onu_data["rx_optical_power_dbm"] is not None
    assert onu_data["optical_loss_db"] > 18.0
    assert len(onu_data["ethernet_ports"]) == 4
    assert onu_data["wifi_config"]["enabled"] is True
    test_onu_id = onu_data["id"]

    # Update ONU
    up_resp = client.put(f"/api/access/onus/{test_onu_id}", json={
        "name": "ONT-TowerA-Penthouse-Updated",
        "fiber_distance_km": 4.5
    })
    assert up_resp.status_code == 200
    assert up_resp.json()["name"] == "ONT-TowerA-Penthouse-Updated"
    assert up_resp.json()["fiber_distance_km"] == 4.5

    # Delete ONU
    del_resp = client.delete(f"/api/access/onus/{test_onu_id}")
    assert del_resp.status_code == 200


def test_api_assign_subscriber(client):
    """
    Verifies binding a subscriber to an ONU.
    """
    # Pick first subscriber from db
    sub_resp = client.get("/api/management/subscribers")
    assert sub_resp.status_code == 200
    subs = sub_resp.json()
    assert len(subs) > 0
    target_sub = subs[0]

    # Assign to onu-b1-apt101
    assign_resp = client.post("/api/access/onus/onu-b1-apt101/assign-subscriber", json={
        "subscriber_id": target_sub["id"]
    })
    assert assign_resp.status_code == 200
    data = assign_resp.json()
    assert data["subscriber_id"] == target_sub["id"]
    assert data["subscriber_name"] == target_sub["full_name"]
    assert data["subscriber_account"] == target_sub["account_number"]


def test_api_simulate_disconnection_and_reconnection(client):
    """
    Verifies simulation of physical fiber cut (LOS) and subsequent ranging reconnection.
    """
    target_onu = "onu-b1-apt102"

    # Simulate Fiber Cut
    cut_resp = client.post(f"/api/access/onus/{target_onu}/simulate-disconnect", json={
        "reason": "fiber_cut"
    })
    assert cut_resp.status_code == 200
    c_data = cut_resp.json()
    assert c_data["status"] == "fiber_cut"
    assert c_data["rx_optical_power_dbm"] == -45.0
    assert "is_simulated" in c_data

    # Verify detail reflects cut
    detail_cut = client.get(f"/api/access/onus/{target_onu}")
    assert detail_cut.json()["status"] == "fiber_cut"
    assert detail_cut.json()["rx_optical_power_dbm"] == -45.0

    # Simulate Reconnection (Ranging and optical lock)
    rec_resp = client.post(f"/api/access/onus/{target_onu}/simulate-reconnect")
    assert rec_resp.status_code == 200
    r_data = rec_resp.json()
    assert r_data["status"] == "online"
    assert r_data["rx_optical_power_dbm"] > -24.0

    # Simulate Optical Attenuation (Macro-bend injection +12.0 dB)
    bend_resp = client.post(f"/api/access/onus/{target_onu}/simulate-attenuation", json={
        "added_attenuation_db": 12.0
    })
    assert bend_resp.status_code == 200
    b_data = bend_resp.json()
    assert b_data["added_attenuation_db"] == 12.0
    assert b_data["rx_optical_power_dbm"] < -24.0


def test_api_optical_topology_tree(client):
    """
    Verifies hierarchical optical topology tree endpoint.
    """
    resp = client.get("/api/access/topology-tree")
    assert resp.status_code == 200
    tree = resp.json()

    assert len(tree) >= 2
    first_olt = tree[0]
    assert "pon_ports" in first_olt
    assert len(first_olt["pon_ports"]) >= 4

    first_port = first_olt["pon_ports"][0]
    assert "onus" in first_port
    assert len(first_port["onus"]) > 0

    first_onu = first_port["onus"][0]
    assert "serial_number" in first_onu
    assert "rx_power_dbm" in first_onu
    assert "distance_km" in first_onu
    assert "splitter_ratio" in first_onu


def test_api_configure_odn_relationship(client):
    """
    Verifies configuring ODN fiber distance, splitter ratio, and extra attenuation
    dynamically through the ODN relationship configuration endpoint.
    """
    target_onu = "onu-b1-apt101"

    # Fetch initial state
    init_resp = client.get(f"/api/access/onus/{target_onu}")
    assert init_resp.status_code == 200
    orig_data = init_resp.json()

    # Reconfigure ODN: change distance to 4.2 km and splitter ratio to 1:16
    cfg_resp = client.post(f"/api/access/onus/{target_onu}/configure-odn", json={
        "fiber_distance_km": 4.2,
        "splitter_ratio": "1:16",
        "added_attenuation_db": 1.5
    })
    assert cfg_resp.status_code == 200
    cfg_data = cfg_resp.json()

    assert cfg_data["is_simulated"] is True
    assert cfg_data["fiber_distance_km"] == 4.2
    assert cfg_data["splitter_ratio"] == "1:16"
    assert cfg_data["rx_optical_power_dbm"] is not None
    # 1:16 splitter loss is 13.8 dB vs 1:32 (17.1 dB), so power should be higher despite added attenuation
    assert cfg_data["rx_optical_power_dbm"] > -25.0

    # Restore original ODN configuration
    client.post(f"/api/access/onus/{target_onu}/configure-odn", json={
        "fiber_distance_km": orig_data["fiber_distance_km"],
        "splitter_ratio": orig_data["splitter_ratio"],
        "added_attenuation_db": 0.0
    })


def test_api_onu_and_olt_statistics(client):
    """
    Verifies device statistics endpoints for ONUs and OLTs:
    optical transceiver diagnostics, Ethernet port counters, and Wi-Fi stats.
    """
    # 1. ONU Statistics
    onu_resp = client.get("/api/access/onus/onu-b1-apt101/statistics")
    assert onu_resp.status_code == 200
    onu_stats = onu_resp.json()

    assert onu_stats["is_simulated"] is True
    assert "disclaimer" in onu_stats
    assert onu_stats["onu_id"] == "onu-b1-apt101"
    assert "rx_optical_power_dbm" in onu_stats
    assert "tx_optical_power_dbm" in onu_stats
    assert "optical_loss_db" in onu_stats
    assert "fiber_distance_km" in onu_stats
    assert "signal_health" in onu_stats
    assert "optical_margin_db" in onu_stats
    assert "rx_bytes" in onu_stats
    assert "tx_bytes" in onu_stats
    assert "rx_packets" in onu_stats
    assert "tx_packets" in onu_stats

    assert "ethernet_ports" in onu_stats
    assert len(onu_stats["ethernet_ports"]) == 4
    ge1 = next(p for p in onu_stats["ethernet_ports"] if p["port"] == "GE1")
    assert ge1["speed_mbps"] == 1000

    assert "wifi_stats" in onu_stats
    w = onu_stats["wifi_stats"]
    assert "ssid" in w
    assert "connected_clients_count" in w

    # 2. OLT Statistics
    olt_resp = client.get("/api/access/olts/olt-dma1-core/statistics")
    assert olt_resp.status_code == 200
    olt_stats = olt_resp.json()

    assert olt_stats["is_simulated"] is True
    assert olt_stats["olt_id"] == "olt-dma1-core"
    assert olt_stats["registered_onus"] >= 4
    assert olt_stats["online_onus"] >= 3
    assert olt_stats["total_capacity"] > 0
    assert olt_stats["capacity_utilization_pct"] > 0
    assert olt_stats["throughput_gbps"] >= 0


def test_subscriber_access_engine_direct():
    """
    Verifies direct programmatic invocation of SubscriberAccessEngine class methods.
    """
    from simulator.optical_engine import SubscriberAccessEngine
    db = SessionLocal()
    try:
        # Optical budget math
        budget = SubscriberAccessEngine.calculate_optical_budget(
            tx_power_dbm=5.0,
            distance_km=2.0,
            splitter_ratio="1:8"
        )
        assert budget["is_simulated"] is True
        assert budget["splitter_loss_db"] == 10.5
        assert budget["rx_optical_power_dbm"] > -20.0

        # Global summary
        summary = SubscriberAccessEngine.get_summary(db)
        assert summary["total_olts"] >= 2
        assert summary["is_simulated"] is True

        # Topology tree
        tree = SubscriberAccessEngine.get_topology_tree(db)
        assert len(tree) >= 2
    finally:
        db.close()


def test_simulator_optical_engine_module_exports():
    """
    Verifies public exports from simulator and simulator.optical_engine.
    """
    import simulator
    from simulator.optical_engine import (
        calculate_optical_budget as calc_budget,
        SPLITTER_LOSS_MAP,
        DEFAULT_FIBER_LOSS_PER_KM,
        DEFAULT_CONNECTOR_LOSS_DB,
        OpticalAccessService,
        SubscriberAccessEngine,
        optical_service
    )

    assert callable(calc_budget)
    assert SPLITTER_LOSS_MAP["1:32"] == 17.1
    assert DEFAULT_FIBER_LOSS_PER_KM == 0.35
    assert DEFAULT_CONNECTOR_LOSS_DB == 1.5
    assert hasattr(simulator, "OpticalAccessService")
    assert hasattr(simulator, "SubscriberAccessEngine")
    assert hasattr(simulator, "optical_service")
    assert hasattr(simulator, "calculate_optical_budget")


def test_network_simulator_optical_integration():
    """
    Verifies seamless integration between NetworkSimulator and Subscriber Access Network:
    OLT creation, ONU registration, ODN reconfiguration, simulated disconnect/reconnect,
    and topology synchronization.
    """
    from backend.app.services.network_engine import network_simulator
    import uuid
    uniq = uuid.uuid4().hex[:6]
    test_olt = None
    test_onu = None
    db = SessionLocal()
    try:
        # 1. Sync optical devices into simulator topology
        sync_res = network_simulator.sync_optical_devices_to_nodes(db=db)
        assert sync_res["is_simulated"] is True
        assert "olt-dma1-core" in network_simulator.nodes
        assert "onu-b1-apt101" in network_simulator.nodes

        # 2. Create dynamic test OLT in simulator
        test_olt = network_simulator.create_olt(
            name=f"OLT-INTEG-{uniq}",
            management_ip=f"10.0.99.{int(uniq[:2], 16) % 200 + 10}",
            mac_address=f"52:54:00:20:{uniq[:2]}:{uniq[2:4]}",
            district="DMA-1 Central",
            db=db
        )
        assert test_olt.id in network_simulator.nodes
        assert network_simulator.nodes[test_olt.id]["node_type"] == "olt"
        assert network_simulator.nodes[test_olt.id]["status"] == "online"

        # 3. Register dynamic test ONU on the new OLT
        port = test_olt.pon_ports[0]
        test_onu = network_simulator.register_onu(
            olt_id=test_olt.id,
            pon_port_id=port.id,
            serial_number=f"HWTC-INTG-{uniq}",
            name=f"ONT-Integ-{uniq}",
            ip_address=f"10.0.99.{int(uniq[4:6], 16) % 200 + 10}",
            mac_address=f"52:54:00:88:{uniq[:2]}:{uniq[2:4]}",
            fiber_distance_km=2.5,
            splitter_ratio="1:32",
            db=db
        )
        assert test_onu.id in network_simulator.nodes
        assert network_simulator.nodes[test_onu.id]["node_type"] == "onu"
        assert network_simulator.nodes[test_onu.id]["status"] == "online"

        # 4. Reconfigure ODN relationship
        reconf_onu = network_simulator.configure_odn_relationship(
            onu_id=test_onu.id,
            fiber_distance_km=3.5,
            splitter_ratio="1:16",
            added_attenuation_db=0.5,
            db=db
        )
        assert reconf_onu["fiber_distance_km"] == 3.5
        assert reconf_onu["splitter_ratio"] == "1:16"
        assert reconf_onu["is_simulated"] is True

        # 5. Simulate ONU Disconnection
        disc_res = network_simulator.simulate_onu_disconnect(
            onu_id=test_onu.id,
            reason="fiber_cut",
            db=db
        )
        assert disc_res["status"] == "fiber_cut"
        assert network_simulator.nodes[test_onu.id]["status"] == "offline"

        # 6. Simulate ONU Reconnection
        rec_res = network_simulator.simulate_onu_reconnect(
            onu_id=test_onu.id,
            db=db
        )
        assert rec_res["status"] == "online"
        assert network_simulator.nodes[test_onu.id]["status"] == "online"

        # 7. Device Statistics via NetworkSimulator
        onu_stats = network_simulator.get_onu_statistics(onu_id=test_onu.id, db=db)
        assert onu_stats["is_simulated"] is True
        assert onu_stats["rx_optical_power_dbm"] is not None
        assert onu_stats["signal_health"] is not None

        olt_stats = network_simulator.get_olt_statistics(olt_id=test_olt.id, db=db)
        assert olt_stats["is_simulated"] is True
        assert olt_stats["registered_onus"] >= 1

        # 8. Optical Summary and Topology via NetworkSimulator
        sum_data = network_simulator.get_optical_summary(db=db)
        assert sum_data["total_olts"] >= 3
        top_data = network_simulator.get_optical_topology(db=db)
        assert len(top_data) >= 3
    finally:
        if test_onu:
            network_simulator.remove_node(test_onu.id)
            optical_service.delete_onu(db, test_onu.id)
        if test_olt:
            network_simulator.remove_node(test_olt.id)
            optical_service.delete_olt(db, test_olt.id)
        db.close()

