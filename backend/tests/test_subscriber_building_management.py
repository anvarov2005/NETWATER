import uuid
import pytest
from backend.app.database import SessionLocal
from backend.app.models.building import Building, Floor, Apartment, ApartmentHistory
from backend.app.models.subscriber import Subscriber
from backend.app.services.management_service import management_service
from backend.app.services.network_engine import network_simulator


def test_seed_sample_building_verification(client):
    """
    Verifies that the realistic sample data for the five-floor building
    with 20 apartments is correctly provisioned and stored in SQLite.
    """
    # Trigger seed endpoint (idempotent)
    resp = client.post("/api/management/seed-sample-building")
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["building_id"] == "BLD-01"
    assert data["total_floors"] == 5
    assert data["total_apartments"] == 20
    assert data["is_simulated"] is True

    # Check building detail endpoint
    b_resp = client.get("/api/management/buildings/BLD-01")
    assert b_resp.status_code == 200
    bld = b_resp.json()
    assert bld["id"] == "BLD-01"
    assert bld["name"] == "Navoiy Residence Tower A"
    assert bld["total_floors"] == 5
    assert len(bld["floors"]) == 5
    assert len(bld["apartments"]) == 20

    # Verify apartment numbers 101-104, 201-204, 301-304, 401-404, 501-504
    apt_numbers = {a["apartment_number"] for a in bld["apartments"]}
    for f in range(1, 6):
        for idx in range(1, 5):
            expected = f"{f * 100 + idx}"
            assert expected in apt_numbers, f"Apartment {expected} must exist"

    # Verify each apartment has an assigned subscriber, device, and IP
    for apt in bld["apartments"]:
        assert apt["resident_name"] is not None
        assert apt["subscriber_id"] is not None
        assert apt["assigned_device_id"] is not None
        assert apt["assigned_ip"] is not None
        assert apt["assigned_ip"].startswith("10.0.2.")


def test_create_and_manage_buildings(client):
    """
    Verifies creating buildings, auto-generating floors, updating, and deleting.
    """
    uid = uuid.uuid4().hex[:6]
    bld_id = f"BLD-TEST-{uid}"

    # 1. Create building with auto-generated floors
    payload = {
        "building_id": bld_id,
        "name": f"Samarkand Heights Complex {uid}",
        "address": f"Registon ko'chasi, {uid}-uy",
        "district": "DMA-3 Residential",
        "total_floors": 4,
        "gps_lat": 39.6542,
        "gps_lng": 66.9758,
        "auto_create_floors": True
    }
    create_resp = client.post("/api/management/buildings", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["id"] == bld_id
    assert created["name"] == payload["name"]
    assert created["district"] == "DMA-3 Residential"

    # Verify floors were auto-created
    fl_resp = client.get(f"/api/management/buildings/{bld_id}/floors")
    assert fl_resp.status_code == 200
    floors = fl_resp.json()
    assert len(floors) == 4
    assert floors[0]["floor_number"] == 1
    assert floors[3]["floor_number"] == 4

    # 2. Reject duplicate building ID
    dup_resp = client.post("/api/management/buildings", json=payload)
    assert dup_resp.status_code == 400
    assert "already exists" in dup_resp.json()["detail"]

    # 3. Update building
    up_resp = client.put(f"/api/management/buildings/{bld_id}", json={
        "name": f"Samarkand Heights Renamed {uid}",
        "total_floors": 6
    })
    assert up_resp.status_code == 200
    assert up_resp.json()["name"] == f"Samarkand Heights Renamed {uid}"

    # 4. Delete building
    del_resp = client.delete(f"/api/management/buildings/{bld_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["success"] is True

    # Confirm 404
    get_404 = client.get(f"/api/management/buildings/{bld_id}")
    assert get_404.status_code == 404


def test_add_floors_and_apartments(client):
    """
    Verifies adding custom floors and individual / batch apartments.
    """
    uid = uuid.uuid4().hex[:6]
    bld_id = f"BLD-FLOORS-{uid}"

    # Create empty building
    client.post("/api/management/buildings", json={
        "building_id": bld_id,
        "name": f"Tashkent Eco-Tower {uid}",
        "address": "Amir Temur shox ko'chasi, 88-bino",
        "district": "DMA-1 Center",
        "total_floors": 2,
        "auto_create_floors": False
    })

    # Add floors manually
    f1_resp = client.post(f"/api/management/buildings/{bld_id}/floors", json={
        "floor_number": 1,
        "description": "Ground Commercial & Lobby"
    })
    assert f1_resp.status_code == 201
    f1 = f1_resp.json()
    assert f1["floor_number"] == 1

    f2_resp = client.post(f"/api/management/buildings/{bld_id}/floors", json={
        "floor_number": 2,
        "description": "2nd Floor Residential"
    })
    assert f2_resp.status_code == 201
    f2 = f2_resp.json()

    # Reject duplicate floor number
    dup_f = client.post(f"/api/management/buildings/{bld_id}/floors", json={"floor_number": 1})
    assert dup_f.status_code == 400

    # Add single apartment
    apt_resp = client.post(f"/api/management/buildings/{bld_id}/apartments", json={
        "apartment_number": "201",
        "floor_id": f2["id"],
        "resident_name": "Aziz Qosimov",
        "contact_phone": "+998901112233",
        "area_sqm": 84.5
    })
    assert apt_resp.status_code == 201
    apt = apt_resp.json()
    assert apt["apartment_number"] == "201"
    assert apt["resident_name"] == "Aziz Qosimov"
    assert apt["area_sqm"] == 84.5

    # Reject duplicate apartment number in same building
    dup_apt = client.post(f"/api/management/buildings/{bld_id}/apartments", json={
        "apartment_number": "201",
        "floor_id": f2["id"]
    })
    assert dup_apt.status_code == 400

    # Batch create remaining apartments on floor 1 & 2
    batch_resp = client.post(f"/api/management/buildings/{bld_id}/apartments/batch", json={
        "start_apartment": 101,
        "count_per_floor": 3,
        "area_sqm": 72.0
    })
    assert batch_resp.status_code == 201
    batch_created = batch_resp.json()
    assert len(batch_created) >= 4  # 3 on fl1 + 2 on fl2 (since 201 already exists)

    # Cleanup building
    client.delete(f"/api/management/buildings/{bld_id}")


def test_subscriber_registration_and_id_assignment(client):
    """
    Verifies subscriber registration, auto/custom subscriber IDs,
    account numbers, ID reassignment, and profile updates.
    """
    uid = uuid.uuid4().hex[:6]
    custom_sub_id = f"SUB-VIP-{uid}"
    custom_acc_num = f"ACC-VIP-{uid}"

    # 1. Register with custom Subscriber ID and Account Number
    sub_payload = {
        "subscriber_id": custom_sub_id,
        "account_number": custom_acc_num,
        "full_name": "Rustam Ibragimov",
        "phone": "+998971234567",
        "email": f"rustam.{uid}@gmail.com",
        "status": "active",
        "balance": 150000.0
    }
    reg_resp = client.post("/api/management/subscribers", json=sub_payload)
    assert reg_resp.status_code == 201
    sub = reg_resp.json()
    assert sub["id"] == custom_sub_id
    assert sub["account_number"] == custom_acc_num
    assert sub["full_name"] == "Rustam Ibragimov"
    assert sub["balance"] == 150000.0

    # 2. Reject duplicate subscriber ID
    dup_sub = client.post("/api/management/subscribers", json=sub_payload)
    assert dup_sub.status_code == 400

    # 3. Register with auto-generated subscriber ID
    auto_resp = client.post("/api/management/subscribers", json={
        "full_name": "Shahnoza Aliyeva",
        "phone": "+998939876543"
    })
    assert auto_resp.status_code == 201
    auto_sub = auto_resp.json()
    assert auto_sub["id"].startswith("SUB-")
    assert auto_sub["account_number"].startswith("ACC-UZB-")

    # 4. Explicitly assign / rename subscriber ID
    new_sub_id = f"SUB-GOLD-{uid}"
    assign_id_resp = client.post(f"/api/management/subscribers/{custom_sub_id}/assign-id", json={
        "new_subscriber_id": new_sub_id
    })
    assert assign_id_resp.status_code == 200
    id_data = assign_id_resp.json()
    assert id_data["success"] is True
    assert id_data["old_subscriber_id"] == custom_sub_id
    assert id_data["new_subscriber_id"] == new_sub_id

    # 5. Update subscriber profile
    up_resp = client.put(f"/api/management/subscribers/{new_sub_id}", json={
        "status": "suspended",
        "balance": 75000.0
    })
    assert up_resp.status_code == 200
    assert up_resp.json()["status"] == "suspended"
    assert up_resp.json()["balance"] == 75000.0

    # Cleanup
    client.delete(f"/api/management/subscribers/{new_sub_id}")
    client.delete(f"/api/management/subscribers/{auto_sub['id']}")


def test_assign_device_and_ip_address(client):
    """
    Verifies assigning virtual network access devices (ONU) and IPv4 addresses
    with validation and simulator synchronization.
    """
    uid = uuid.uuid4().hex[:6]
    test_sub_id = f"SUB-DEV-{uid}"

    # Register subscriber
    client.post("/api/management/subscribers", json={
        "subscriber_id": test_sub_id,
        "full_name": "Davronbek Zokirov",
        "phone": "+998905556677"
    })

    # Assign virtual access device (use existing canonical onu-b1-apt101)
    dev_resp = client.post(f"/api/management/subscribers/{test_sub_id}/assign-device", json={
        "device_id": "onu-b1-apt101",
        "device_type": "onu"
    })
    assert dev_resp.status_code == 200
    dev_data = dev_resp.json()
    assert dev_data["success"] is True
    assert dev_data["device_id"] == "onu-b1-apt101"
    assert dev_data["subscriber_id"] == test_sub_id

    # Assign valid static IP address
    valid_ip = "10.0.2.195"
    ip_resp = client.post(f"/api/management/subscribers/{test_sub_id}/assign-ip", json={
        "ip_address": valid_ip,
        "subnet_cidr": "10.0.2.0/24",
        "gateway_ip": "10.0.2.1"
    })
    assert ip_resp.status_code == 200
    ip_data = ip_resp.json()
    assert ip_data["success"] is True
    assert ip_data["ip_address"] == valid_ip
    assert ip_data["subnet_mask"] == "255.255.255.0"

    # Reject invalid IPv4 address format
    bad_ip_resp = client.post(f"/api/management/subscribers/{test_sub_id}/assign-ip", json={
        "ip_address": "999.300.1.1",
        "subnet_cidr": "10.0.2.0/24"
    })
    assert bad_ip_resp.status_code == 400

    # Reject IP outside subnet
    out_ip_resp = client.post(f"/api/management/subscribers/{test_sub_id}/assign-ip", json={
        "ip_address": "192.168.1.50",
        "subnet_cidr": "10.0.2.0/24"
    })
    assert out_ip_resp.status_code == 400

    # Test auto-allocating IP address from pool (ip_address=None)
    auto_ip_resp = client.post(f"/api/management/subscribers/{test_sub_id}/assign-ip", json={
        "subnet_cidr": "10.0.2.0/24",
        "gateway_ip": "10.0.2.1"
    })
    assert auto_ip_resp.status_code == 200
    auto_ip_data = auto_ip_resp.json()
    assert auto_ip_data["success"] is True
    assert auto_ip_data["ip_address"].startswith("10.0.2.")

    # Cleanup
    client.delete(f"/api/management/subscribers/{test_sub_id}")


def test_connect_apartment_to_access_topology(client):
    """
    Verifies connecting an apartment to the virtual access topology,
    computing the optical path, and tracing the full hierarchy.
    """
    # Pick apartment 101 from BLD-01
    b_resp = client.get("/api/management/buildings/BLD-01")
    assert b_resp.status_code == 200
    apt101 = next(a for a in b_resp.json()["apartments"] if a["apartment_number"] == "101")
    apt_id = apt101["id"]

    # Connect to topology
    conn_resp = client.post(f"/api/management/apartments/{apt_id}/connect-access-topology", json={
        "olt_id": "olt-dma1-core",
        "pon_port_id": "olt-dma1-core-pon1",
        "onu_model": "EchoLife EG8145V5 GPON ONT",
        "fiber_distance_km": 1.7,
        "splitter_ratio": "1:32"
    })
    assert conn_resp.status_code == 200
    conn = conn_resp.json()
    assert conn["connection_status"] == "connected"
    assert conn["is_simulated"] is True
    assert "optical_path" in conn
    assert conn["optical_path"]["splitter_ratio"] == "1:32"
    assert conn["optical_path"]["distance_km"] == 1.7
    assert conn["optical_path"]["rx_optical_power_dbm"] > -24.0

    # Query full access topology path
    topo_resp = client.get(f"/api/management/apartments/{apt_id}/access-topology")
    assert topo_resp.status_code == 200
    topo = topo_resp.json()
    assert topo["connection_status"] == "connected"
    assert topo["building_id"] == "BLD-01"
    assert "optical_path" in topo
    assert topo["optical_path"]["olt_id"] == "olt-dma1-core"
    assert topo["optical_path"]["pon_port_id"] == "olt-dma1-core-pon1"
    assert "virtual_device" in topo
    assert topo["virtual_device"]["ip_address"] is not None


def test_apartment_history_view_and_logging(client):
    """
    Verifies viewing apartment lifecycle event history and adding custom audit notes.
    """
    b_resp = client.get("/api/management/buildings/BLD-01")
    apt102 = next(a for a in b_resp.json()["apartments"] if a["apartment_number"] == "102")
    apt_id = apt102["id"]

    # Query existing history
    h_resp = client.get(f"/api/management/apartments/{apt_id}/history")
    assert h_resp.status_code == 200
    hist = h_resp.json()
    assert hist["apartment_id"] == apt_id
    assert hist["apartment_number"] == "102"
    assert hist["total_events"] >= 3
    event_types = {e["event_type"] for e in hist["history"]}
    assert "apartment_created" in event_types or "resident_registered" in event_types

    # Add custom inspection / maintenance event
    add_h = client.post(f"/api/management/apartments/{apt_id}/history", json={
        "event_type": "inspection",
        "title": "Annual Smart Meter & Optical Port Inspection",
        "description": "Optical signal checked at -19.4 dBm. Water meter pulse verified normal.",
        "performed_by": "lead_inspector_odil",
        "metadata": {"rx_power_verified": -19.4, "meter_state": "normal"}
    })
    assert add_h.status_code == 201
    h_created = add_h.json()
    assert h_created["success"] is True
    assert h_created["event_type"] == "inspection"

    # Verify event appears at top of history
    refreshed = client.get(f"/api/management/apartments/{apt_id}/history").json()
    first_event = refreshed["history"][0]
    assert first_event["event_type"] == "inspection"
    assert first_event["title"] == "Annual Smart Meter & Optical Port Inspection"
    assert first_event["performed_by"] == "lead_inspector_odil"


def test_search_and_filter_subscribers(client):
    """
    Verifies searching and filtering subscribers across text queries,
    status, building ID, district, and device association.
    """
    # 1. Search by name
    s1 = client.get("/api/management/subscribers?search=Anvar Rahimov").json()
    assert len(s1) >= 1
    assert any("Anvar Rahimov" in sub["full_name"] for sub in s1)

    # 2. Search by account number
    s2 = client.get("/api/management/subscribers?search=ACC-UZB-99101").json()
    assert len(s2) == 1
    assert s2[0]["account_number"] == "ACC-UZB-99101"

    # 3. Filter by status
    s_active = client.get("/api/management/subscribers?status=active").json()
    assert len(s_active) >= 10
    assert all(sub["status"] == "active" for sub in s_active)

    # 4. Filter by building ID
    s_bld = client.get("/api/management/subscribers?building_id=BLD-01").json()
    assert len(s_bld) >= 15
    assert all(sub["building_id"] == "BLD-01" for sub in s_bld)

    # 5. Filter by device attachment
    s_dev = client.get("/api/management/subscribers?has_device=true").json()
    assert len(s_dev) >= 10
    assert all(sub["assigned_device_id"] is not None for sub in s_dev)


def test_individual_subscriber_information_dossier(client):
    """
    Verifies viewing comprehensive 360-degree subscriber information:
    profile, apartment details, virtual access device, water meters, and history.
    """
    # Fetch subscriber SUB-100101
    resp = client.get("/api/management/subscribers/SUB-100101")
    assert resp.status_code == 200
    sub = resp.json()

    assert sub["id"] == "SUB-100101"
    assert sub["full_name"] == "Anvar Rahimov"
    assert sub["account_number"] == "ACC-UZB-99101"

    # Apartment details
    assert sub["apartment_details"] is not None
    apt = sub["apartment_details"]
    assert apt["apartment_number"] == "101"
    assert apt["building_name"] == "Navoiy Residence Tower A"
    assert apt["district"] == "DMA-1 Center"

    # Virtual access device details
    assert sub["virtual_access_device"] is not None
    dev = sub["virtual_access_device"]
    assert dev["device_type"] == "optical_onu"
    assert dev["ip_address"] == "10.0.2.101"
    assert dev["is_simulated"] is True
    assert "optical_onu" in dev["device_type"]
    assert "ethernet_ports" in dev
    assert len(dev["ethernet_ports"]) == 4
    assert "wifi_config" in dev

    # Water meters
    assert isinstance(sub["water_meters"], list)
    assert len(sub["water_meters"]) >= 1

    # History
    assert isinstance(sub["history"], list)
    assert len(sub["history"]) >= 1
