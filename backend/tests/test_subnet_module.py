import pytest
from backend.app.services.subnet_service import (
    validate_ipv4,
    is_valid_ipv4,
    validate_cidr_notation,
    is_valid_cidr,
    ip_to_int,
    int_to_ip,
    cidr_to_mask,
    mask_to_cidr,
    is_valid_netmask,
    mask_to_wildcard,
    to_binary_dotted,
    classify_ipv4,
    calculate_subnet,
    is_ip_in_subnet,
    is_ip_usable,
    get_usable_host_range,
    validate_gateway_for_subnet,
    divide_subnet,
    validate_mac_address,
    VlanDhcpService,
    subnet_service,
    SubnetEngine,
)
from backend.app.database import SessionLocal
from backend.app.models.network import NetworkVlan, DhcpPool, DhcpLease, NetworkNode
from backend.app.services.network_engine import network_simulator
import simulator
from simulator.subnet_engine import SubnetEngine as SimSubnetEngine


# ============================================================================
# Unit Tests: Pure Mathematical IPv4 & Subnet Engine
# ============================================================================

def test_ipv4_validation_valid():
    valid, err = validate_ipv4("192.168.1.1")
    assert valid is True
    assert err is None

    valid, err = validate_ipv4("10.0.0.1")
    assert valid is True

    valid, err = validate_ipv4("0.0.0.0")
    assert valid is True

    valid, err = validate_ipv4("255.255.255.255")
    assert valid is True


def test_ipv4_validation_invalid_edge_cases():
    # Leading zeros (rejected to avoid octal confusion)
    valid, err = validate_ipv4("192.168.01.1")
    assert valid is False
    assert "leading zeros" in err

    # Out of range octet (>255)
    valid, err = validate_ipv4("192.168.1.256")
    assert valid is False
    assert "out of valid range" in err

    # Negative number
    valid, err = validate_ipv4("192.168.-1.1")
    assert valid is False

    # Letters and non-digits
    valid, err = validate_ipv4("192.168.a.1")
    assert valid is False
    assert "non-numeric" in err

    # Incorrect octet count
    valid, err = validate_ipv4("192.168.1")
    assert valid is False
    assert "exactly 4 octets" in err

    valid, err = validate_ipv4("192.168.1.1.1")
    assert valid is False

    # Empty string or spaces
    valid, err = validate_ipv4("   ")
    assert valid is False
    assert "cannot be empty" in err


def test_ip_integer_conversion():
    assert ip_to_int("0.0.0.0") == 0
    assert ip_to_int("255.255.255.255") == 0xFFFFFFFF
    assert ip_to_int("192.168.1.1") == 3232235777
    assert int_to_ip(3232235777) == "192.168.1.1"

    with pytest.raises(ValueError):
        int_to_ip(-1)

    with pytest.raises(ValueError):
        int_to_ip(0x100000000)


def test_cidr_and_mask_conversion():
    assert cidr_to_mask(24) == "255.255.255.0"
    assert cidr_to_mask(32) == "255.255.255.255"
    assert cidr_to_mask(0) == "0.0.0.0"
    assert cidr_to_mask(16) == "255.255.0.0"
    assert cidr_to_mask(8) == "255.0.0.0"
    assert cidr_to_mask(30) == "255.255.255.252"

    assert mask_to_cidr("255.255.255.0") == 24
    assert mask_to_cidr("255.255.255.252") == 30
    assert mask_to_cidr("255.0.0.0") == 8
    assert mask_to_cidr("0.0.0.0") == 0

    # Non-contiguous masks rejected
    with pytest.raises(ValueError, match="non-contiguous"):
        mask_to_cidr("255.255.254.1")

    with pytest.raises(ValueError, match="non-contiguous"):
        mask_to_cidr("255.0.255.0")


def test_mask_to_wildcard():
    assert mask_to_wildcard("255.255.255.0") == "0.0.0.255"
    assert mask_to_wildcard("255.255.0.0") == "0.0.255.255"
    assert mask_to_wildcard("255.255.255.252") == "0.0.0.3"
    assert mask_to_wildcard("255.255.255.255") == "0.0.0.0"


def test_ipv4_classification():
    c_priv_10 = classify_ipv4("10.5.20.1")
    assert c_priv_10["is_private"] is True
    assert c_priv_10["ip_class"] == "A"
    assert "RFC 1918" in c_priv_10["scope"]

    c_priv_172 = classify_ipv4("172.16.50.1")
    assert c_priv_172["is_private"] is True
    assert c_priv_172["ip_class"] == "B"

    c_priv_192 = classify_ipv4("192.168.10.15")
    assert c_priv_192["is_private"] is True
    assert c_priv_192["ip_class"] == "C"

    c_loopback = classify_ipv4("127.0.0.1")
    assert "Loopback" in c_loopback["scope"]

    c_apipa = classify_ipv4("169.254.10.20")
    assert "Link-Local" in c_apipa["scope"]

    c_multicast = classify_ipv4("224.0.0.1")
    assert "Multicast" in c_multicast["scope"]
    assert "D" in c_multicast["ip_class"]

    c_public = classify_ipv4("8.8.8.8")
    assert c_public["is_private"] is False
    assert c_public["scope"] == "Public Internet"


def test_standard_subnet_calculation():
    res = calculate_subnet("192.168.1.100/24")
    assert res["network_address"] == "192.168.1.0"
    assert res["broadcast_address"] == "192.168.1.255"
    assert res["first_usable_ip"] == "192.168.1.1"
    assert res["last_usable_ip"] == "192.168.1.254"
    assert res["total_addresses"] == 256
    assert res["usable_hosts"] == 254
    assert res["cidr_prefix"] == 24
    assert res["subnet_mask"] == "255.255.255.0"
    assert res["wildcard_mask"] == "0.0.0.255"


def test_edge_case_subnets():
    # /32 Host route
    s32 = calculate_subnet("10.0.0.5/32")
    assert s32["network_address"] == "10.0.0.5"
    assert s32["usable_hosts"] == 1
    assert s32["first_usable_ip"] == "10.0.0.5"
    assert s32["last_usable_ip"] == "10.0.0.5"
    assert "Host Route" in s32["broadcast_address"]

    # /31 RFC 3021 Point-to-Point link
    s31 = calculate_subnet("10.0.0.4/31")
    assert s31["network_address"] == "10.0.0.4"
    assert s31["usable_hosts"] == 2
    assert s31["first_usable_ip"] == "10.0.0.4"
    assert s31["last_usable_ip"] == "10.0.0.5"
    assert "RFC 3021" in s31["broadcast_address"]

    # /0 Default Internet Route
    s0 = calculate_subnet("0.0.0.0/0")
    assert s0["network_address"] == "0.0.0.0"
    assert s0["broadcast_address"] == "255.255.255.255"
    assert s0["usable_hosts"] == 4294967294


def test_gateway_validation():
    # Valid gateway in 192.168.1.0/24
    valid, err = validate_gateway_for_subnet("192.168.1.1", "192.168.1.0/24")
    assert valid is True
    assert err is None

    # Gateway cannot be network address
    valid, err = validate_gateway_for_subnet("192.168.1.0", "192.168.1.0/24")
    assert valid is False
    assert "cannot be the Subnet Network Address" in err

    # Gateway cannot be broadcast address
    valid, err = validate_gateway_for_subnet("192.168.1.255", "192.168.1.0/24")
    assert valid is False
    assert "cannot be the Subnet Broadcast Address" in err

    # Gateway outside subnet
    valid, err = validate_gateway_for_subnet("192.168.2.1", "192.168.1.0/24")
    assert valid is False
    assert "outside the usable host range" in err

    # /31 P2P gateway
    valid, _ = validate_gateway_for_subnet("10.0.0.4", "10.0.0.4/31")
    assert valid is True
    valid, _ = validate_gateway_for_subnet("10.0.0.5", "10.0.0.4/31")
    assert valid is True
    valid, err = validate_gateway_for_subnet("10.0.0.6", "10.0.0.4/31")
    assert valid is False


def test_subnet_division_equal():
    div = divide_subnet("192.168.1.0/24", num_subnets=4)
    assert div["mode"] == "equal_division"
    assert div["requested_subnets"] == 4
    assert div["new_prefix"] == 26
    assert len(div["subnets"]) == 4

    subnets = div["subnets"]
    assert subnets[0]["network_address"] == "192.168.1.0"
    assert subnets[0]["usable_hosts"] == 62
    assert subnets[1]["network_address"] == "192.168.1.64"
    assert subnets[2]["network_address"] == "192.168.1.128"
    assert subnets[3]["network_address"] == "192.168.1.192"


def test_subnet_division_vlsm():
    reqs = [
        {"name": "Engineering LAN", "hosts_needed": 100},
        {"name": "DMA Water Pumps", "hosts_needed": 50},
        {"name": "Telemetry Servers", "hosts_needed": 25},
        {"name": "P2P Core Link", "hosts_needed": 2}
    ]
    div = divide_subnet("172.16.0.0/22", host_requirements=reqs)
    assert div["mode"] == "vlsm"
    assert div["allocated_subnets_count"] == 4
    assert len(div["subnets"]) == 4

    # Largest subnet should be allocated first
    s1 = div["subnets"][0]
    assert s1["subnet_name"] == "Engineering LAN"
    assert s1["cidr_prefix"] == 25  # 128 addresses, 126 hosts >= 100
    assert s1["network_address"] == "172.16.0.0"

    s2 = div["subnets"][1]
    assert s2["subnet_name"] == "DMA Water Pumps"
    assert s2["cidr_prefix"] == 26  # 64 addresses, 62 hosts >= 50
    assert s2["network_address"] == "172.16.0.128"


def test_vlsm_exhaustion_error():
    # Only 64 addresses in /26 (62 usable). Requesting 100 hosts must fail.
    reqs = [{"name": "Too Big", "hosts_needed": 100}]
    with pytest.raises(ValueError, match="larger than base network"):
        divide_subnet("192.168.1.0/26", host_requirements=reqs)


# ============================================================================
# API Integration Tests (FastAPI Endpoints)
# ============================================================================

def test_api_subnet_calculate(client):
    payload = {
        "ip_address": "10.0.2.15",
        "prefix_or_mask": "24"
    }
    resp = client.post("/api/network/subnet/calculate", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["network_address"] == "10.0.2.0"
    assert data["broadcast_address"] == "10.0.2.255"
    assert data["usable_hosts"] == 254
    assert data["cidr_prefix"] == 24
    assert data["is_simulated"] is True
    assert "mask_binary" in data
    assert "ip_binary" in data


def test_api_subnet_calculate_invalid(client):
    payload = {
        "ip_address": "999.1.1.1",
        "prefix_or_mask": "24"
    }
    resp = client.post("/api/network/subnet/calculate", json=payload)
    assert resp.status_code == 400
    assert "out of valid range" in resp.json()["detail"]


def test_api_subnet_divide_equal(client):
    payload = {
        "base_cidr": "10.50.0.0/22",
        "num_subnets": 4
    }
    resp = client.post("/api/network/subnet/divide", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["mode"] == "equal_division"
    assert len(data["subnets"]) == 4
    assert data["new_prefix"] == 24


def test_api_subnet_validate_gateway(client):
    resp = client.post("/api/network/subnet/validate-gateway", json={
        "gateway_ip": "10.0.2.1",
        "subnet_cidr": "10.0.2.0/24"
    })
    assert resp.status_code == 200
    assert resp.json()["is_valid"] is True

    resp_invalid = client.post("/api/network/subnet/validate-gateway", json={
        "gateway_ip": "10.0.2.255",
        "subnet_cidr": "10.0.2.0/24"
    })
    assert resp_invalid.status_code == 200
    assert resp_invalid.json()["is_valid"] is False
    assert "Broadcast Address" in resp_invalid.json()["error_message"]


def test_api_vlans_crud(client):
    # List VLANs (seeded with default OT VLANs)
    resp = client.get("/api/network/vlans")
    assert resp.status_code == 200
    vlans = resp.json()
    assert len(vlans) >= 5

    # Create new VLAN
    vlan_id = 99
    new_vlan_payload = {
        "vlan_id": vlan_id,
        "name": "District Reservoir Sensors",
        "description": "Sensors on Water Tank 4",
        "subnet_cidr": "10.0.99.0/24",
        "gateway_ip": "10.0.99.1",
        "dhcp_enabled": True
    }
    create_resp = client.post("/api/network/vlans", json=new_vlan_payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["vlan_id"] == vlan_id
    assert created["name"] == "District Reservoir Sensors"

    # Update VLAN
    update_resp = client.put(f"/api/network/vlans/{vlan_id}", json={
        "name": "District Reservoir Sensors Updated",
        "description": "Updated sensor group"
    })
    assert update_resp.status_code == 200
    assert update_resp.json()["name"] == "District Reservoir Sensors Updated"

    # Delete VLAN
    del_resp = client.delete(f"/api/network/vlans/{vlan_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["success"] is True

    # VLAN 1 protection check
    del_vlan1 = client.delete("/api/network/vlans/1")
    assert del_vlan1.status_code == 400
    assert "Default Management VLAN 1 cannot be deleted" in del_vlan1.json()["detail"]


def test_api_vlan_assign_port(client):
    assign_payload = {
        "node_id": "GW-CORE",
        "port_id": "eth0",
        "vlan_id": 10,
        "port_mode": "access"
    }
    resp = client.post("/api/network/vlans/assign-port", json=assign_payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["node_id"] == "GW-CORE"
    assert data["port_id"] == "eth0"
    assert data["vlan_id"] == 10
    assert data["port_mode"] == "access"


def test_api_dhcp_pools_and_leases(client):
    # List pools
    resp = client.get("/api/network/dhcp/pools")
    assert resp.status_code == 200
    pools = resp.json()
    assert len(pools) >= 2

    target_pool = pools[0]
    pool_id = target_pool["id"]

    # Request lease simulation
    mac_test = "52:54:00:AA:BB:CC"
    lease_payload = {
        "pool_id": pool_id,
        "mac_address": mac_test,
        "client_hostname": "PLC-Edge-Test",
        "device_id": "RTU-DMA1"
    }
    lease_resp = client.post("/api/network/dhcp/request-lease", json=lease_payload)
    assert lease_resp.status_code == 200
    ldata = lease_resp.json()
    assert "ip_address" in ldata
    assert ldata["is_simulated"] is True
    lease_id = ldata["lease_id"]

    # Verify simulator node was updated with new IP
    node_rtu = network_simulator.nodes.get("RTU-DMA1")
    assert node_rtu["ip_address"] == ldata["ip_address"]

    # Request again with same MAC -> Renew lease
    renew_resp = client.post("/api/network/dhcp/request-lease", json=lease_payload)
    assert renew_resp.status_code == 200
    assert renew_resp.json()["is_renewed"] is True

    # List leases
    leases_resp = client.get("/api/network/dhcp/leases")
    assert leases_resp.status_code == 200
    all_leases = leases_resp.json()
    assert any(l["id"] == lease_id for l in all_leases)

    # Release lease
    rel_resp = client.post(f"/api/network/dhcp/release-lease/{lease_id}")
    assert rel_resp.status_code == 200
    assert rel_resp.json()["success"] is True


# ============================================================================
# Additional Edge Case & Network Simulator Integration Tests
# ============================================================================

def test_ipv4_validation_unicode_and_types():
    """Validates type safety, unicode rejection, and internal whitespace."""
    # Non-string types
    assert validate_ipv4(None)[0] is False
    assert validate_ipv4(12345)[0] is False
    assert validate_ipv4(192.168)[0] is False
    assert validate_ipv4(True)[0] is False
    assert validate_ipv4([])[0] is False
    assert validate_ipv4({})[0] is False

    # Unicode numerals must be rejected
    assert validate_ipv4("１92.168.1.1")[0] is False
    assert validate_ipv4("192.١68.1.1")[0] is False

    # Internal whitespace rejected
    assert validate_ipv4("192. 168.1.1")[0] is False
    assert validate_ipv4("192.168.1. 1")[0] is False
    assert validate_ipv4("192.168.\t1.1")[0] is False

    # Empty octets and consecutive dots
    assert validate_ipv4("192..1.1")[0] is False
    assert validate_ipv4("...1")[0] is False
    assert validate_ipv4("1...")[0] is False
    assert validate_ipv4(".192.168.1.1")[0] is False
    assert validate_ipv4("192.168.1.1.")[0] is False

    # is_valid_ipv4 helper
    assert is_valid_ipv4("10.0.0.1") is True
    assert is_valid_ipv4("10.0.0.256") is False


def test_cidr_validation_edge_cases():
    """Tests CIDR notation parser and validators."""
    # Valid CIDRs
    valid, err, ip_p, pref = validate_cidr_notation("192.168.1.0/24")
    assert valid is True
    assert err is None
    assert ip_p == "192.168.1.0"
    assert pref == 24
    assert is_valid_cidr("192.168.1.0/24") is True
    assert is_valid_cidr("10.0.0.1/32") is True
    assert is_valid_cidr("0.0.0.0/0") is True

    # Invalid CIDRs
    assert is_valid_cidr("192.168.1.0/33") is False
    assert is_valid_cidr("192.168.1.0/-1") is False
    assert is_valid_cidr("192.168.1.0/abc") is False
    assert is_valid_cidr("192.168.1.0") is False
    assert is_valid_cidr(None) is False


def test_subnet_mask_calculation_prefix_sweep():
    """Sweeps all 33 valid CIDR prefixes (0-32) and checks mask round-trip."""
    expected_masks = {
        0: "0.0.0.0",
        8: "255.0.0.0",
        16: "255.255.0.0",
        24: "255.255.255.0",
        28: "255.255.255.240",
        30: "255.255.255.252",
        31: "255.255.255.254",
        32: "255.255.255.255",
    }
    for prefix, expected_mask in expected_masks.items():
        assert cidr_to_mask(prefix) == expected_mask
        assert mask_to_cidr(expected_mask) == prefix
        assert is_valid_netmask(expected_mask) is True

    # Full sweep 0 to 32
    for p in range(33):
        mask = cidr_to_mask(p)
        assert mask_to_cidr(mask) == p
        assert is_valid_netmask(mask) is True

    # Out of range prefix
    with pytest.raises(ValueError):
        cidr_to_mask(-1)
    with pytest.raises(ValueError):
        cidr_to_mask(33)
    with pytest.raises(ValueError):
        cidr_to_mask("24")

    # Non-contiguous netmasks
    assert is_valid_netmask("255.255.255.129") is False
    assert is_valid_netmask("255.0.255.0") is False
    assert is_valid_netmask("128.0.0.1") is False


def test_calculate_subnet_flexible_inputs():
    """Tests calculate_subnet supporting various mask / prefix input styles."""
    # String prefix in CIDR format
    s1 = calculate_subnet("10.0.0.5/16")
    assert s1["network_address"] == "10.0.0.0"
    assert s1["cidr_prefix"] == 16

    # IP with separate int prefix
    s2 = calculate_subnet("10.0.0.5", 16)
    assert s2["network_address"] == "10.0.0.0"
    assert s2["cidr_prefix"] == 16

    # IP with separate string prefix
    s3 = calculate_subnet("10.0.0.5", "/16")
    assert s3["network_address"] == "10.0.0.0"
    assert s3["cidr_prefix"] == 16

    # IP with separate dotted mask
    s4 = calculate_subnet("10.0.0.5", "255.255.0.0")
    assert s4["network_address"] == "10.0.0.0"
    assert s4["cidr_prefix"] == 16

    # Non-string input
    with pytest.raises(ValueError):
        calculate_subnet(12345)


def test_ip_in_subnet_and_usable_helpers():
    """Tests is_ip_in_subnet, is_ip_usable, and get_usable_host_range."""
    sub = "192.168.1.0/24"
    assert is_ip_in_subnet("192.168.1.50", sub) is True
    assert is_ip_in_subnet("192.168.1.0", sub) is True
    assert is_ip_in_subnet("192.168.1.255", sub) is True
    assert is_ip_in_subnet("192.168.2.1", sub) is False

    # Usable hosts (excludes network and broadcast)
    assert is_ip_usable("192.168.1.0", sub) is False  # Network
    assert is_ip_usable("192.168.1.255", sub) is False  # Broadcast
    assert is_ip_usable("192.168.1.1", sub) is True
    assert is_ip_usable("192.168.1.254", sub) is True
    assert is_ip_usable("192.168.2.1", sub) is False

    first, last = get_usable_host_range(sub)
    assert first == "192.168.1.1"
    assert last == "192.168.1.254"


def test_mac_address_validation():
    """Tests MAC address formats and validation."""
    assert validate_mac_address("52:54:00:12:34:56")[0] is True
    assert validate_mac_address("52-54-00-12-34-56")[0] is True
    assert validate_mac_address("5254.0012.3456")[0] is True

    # Invalid MACs
    assert validate_mac_address("52:54:00:12:34")[0] is False  # 5 octets
    assert validate_mac_address("52:54:00:12:34:56:78")[0] is False  # 7 octets
    assert validate_mac_address("52:54:00:12:34:ZZ")[0] is False  # non-hex
    assert validate_mac_address("")[0] is False
    assert validate_mac_address(None)[0] is False


def test_vlsm_edge_cases():
    """Tests VLSM boundary alignment and division errors."""
    # Non-power of 2 equal division (3 subnets borrows 2 bits -> /26 subnets)
    div3 = divide_subnet("192.168.1.0/24", num_subnets=3)
    assert len(div3["subnets"]) == 3
    assert div3["new_prefix"] == 26

    # Invalid num_subnets
    with pytest.raises(ValueError):
        divide_subnet("192.168.1.0/24", num_subnets=0)
    with pytest.raises(ValueError):
        divide_subnet("192.168.1.0/24", num_subnets=-2)

    # Empty or invalid host requirements
    with pytest.raises(ValueError):
        divide_subnet("192.168.1.0/24", host_requirements=[])
    with pytest.raises(ValueError):
        divide_subnet("192.168.1.0/24", host_requirements=[{"name": "Bad", "hosts_needed": -5}])

    # Exceeding /32
    with pytest.raises(ValueError, match="exceeds /32"):
        divide_subnet("192.168.1.0/31", num_subnets=4)


def test_vlan_service_crud_and_edge_cases(client):
    """Tests VlanDhcpService direct methods and VLAN ID edge cases."""
    db = SessionLocal()
    try:
        # Invalid VLAN ID: 0 (reserved)
        with pytest.raises(ValueError, match="IEEE 802.1Q"):
            VlanDhcpService.create_vlan(db, vlan_id=0, name="Zero", subnet_cidr="10.0.0.0/24", gateway_ip="10.0.0.1")

        # Invalid VLAN ID: 4095 (reserved)
        with pytest.raises(ValueError, match="IEEE 802.1Q"):
            VlanDhcpService.create_vlan(db, vlan_id=4095, name="Max", subnet_cidr="10.0.0.0/24", gateway_ip="10.0.0.1")

        # Create valid VLAN 250
        vlan250 = VlanDhcpService.create_vlan(
            db,
            vlan_id=250,
            name="Testing LAN 250",
            subnet_cidr="10.250.0.0/24",
            gateway_ip="10.250.0.1"
        )
        assert vlan250.vlan_id == 250

        # Duplicate VLAN ID rejected
        with pytest.raises(ValueError, match="already exists"):
            VlanDhcpService.create_vlan(
                db,
                vlan_id=250,
                name="Duplicate LAN",
                subnet_cidr="10.250.0.0/24",
                gateway_ip="10.250.0.1"
            )

        # Deleting VLAN 1 protected
        with pytest.raises(ValueError, match="cannot be deleted"):
            VlanDhcpService.delete_vlan(db, vlan_id=1)

        # Clean up VLAN 250
        assert VlanDhcpService.delete_vlan(db, vlan_id=250) is True
    finally:
        db.close()


def test_dhcp_pool_service_crud_and_exhaustion():
    """Tests DHCP pool creation validation and exhaustion."""
    db = SessionLocal()
    try:
        # Invalid: range_start > range_end
        with pytest.raises(ValueError, match="cannot be greater"):
            VlanDhcpService.create_dhcp_pool(
                db,
                name="Inverted Pool",
                subnet_cidr="10.200.0.0/24",
                gateway_ip="10.200.0.1",
                range_start="10.200.0.50",
                range_end="10.200.0.20"
            )

        # Invalid: range outside subnet
        with pytest.raises(ValueError, match="outside usable range"):
            VlanDhcpService.create_dhcp_pool(
                db,
                name="Out of Subnet Pool",
                subnet_cidr="10.200.0.0/24",
                gateway_ip="10.200.0.1",
                range_start="10.200.1.10",
                range_end="10.200.1.20"
            )

        # Create a tiny pool of exactly 2 addresses: 10.200.0.10 and 10.200.0.11
        tiny_pool = VlanDhcpService.create_dhcp_pool(
            db,
            name="Tiny Test Pool",
            subnet_cidr="10.200.0.0/24",
            gateway_ip="10.200.0.1",
            range_start="10.200.0.10",
            range_end="10.200.0.11",
            lease_time_seconds=3600
        )
        pid = tiny_pool.id

        # Lease 1
        l1 = VlanDhcpService.request_dhcp_lease(db, pid, "52:54:00:00:00:01", "Client-1")
        assert l1["ip_address"] == "10.200.0.10"

        # Lease 2
        l2 = VlanDhcpService.request_dhcp_lease(db, pid, "52:54:00:00:00:02", "Client-2")
        assert l2["ip_address"] == "10.200.0.11"

        # Lease 3: Pool exhausted!
        with pytest.raises(ValueError, match="completely exhausted"):
            VlanDhcpService.request_dhcp_lease(db, pid, "52:54:00:00:00:03", "Client-3")

        # Release Lease 1
        assert VlanDhcpService.release_dhcp_lease(db, l1["lease_id"]) is True

        # Now Lease 3 can acquire the freed IP (10.200.0.10)
        l3 = VlanDhcpService.request_dhcp_lease(db, pid, "52:54:00:00:00:03", "Client-3")
        assert l3["ip_address"] == "10.200.0.10"
    finally:
        db.close()


def test_network_simulator_subnet_and_vlan_integration():
    """Verifies that NetworkSimulator directly exposes subnet, VLAN, and DHCP methods."""
    # 1. Mathematical calculation via network_simulator
    calc = network_simulator.calculate_subnet("172.20.0.0/23")
    assert calc["network_address"] == "172.20.0.0"
    assert calc["usable_hosts"] == 510
    assert calc["cidr_prefix"] == 23

    # 2. Validation helpers via network_simulator
    assert network_simulator.validate_ipv4("172.20.0.1")[0] is True
    assert network_simulator.validate_ipv4("172.20.0.300")[0] is False
    assert network_simulator.validate_gateway("172.20.0.1", "172.20.0.0/23")[0] is True
    assert network_simulator.validate_gateway("172.20.0.0", "172.20.0.0/23")[0] is False

    # 3. Subnet division via network_simulator
    div = network_simulator.divide_subnet("172.20.0.0/23", num_subnets=2)
    assert len(div["subnets"]) == 2
    assert div["new_prefix"] == 24

    # 4. VLAN creation & retrieval via network_simulator
    vlan300 = network_simulator.create_vlan(
        vlan_id=300,
        name="Telemetry IoT Ring",
        subnet_cidr="10.30.0.0/24",
        gateway_ip="10.30.0.1"
    )
    assert vlan300["vlan_id"] == 300
    all_vlans = network_simulator.get_vlans()
    assert any(v["vlan_id"] == 300 for v in all_vlans)

    # 5. Port VLAN assignment via network_simulator
    port_cfg = network_simulator.assign_port_vlan("GW-CORE", "eth2", vlan_id=300, port_mode="access")
    assert port_cfg["vlan_id"] == 300
    assert port_cfg["port_mode"] == "access"

    pv = network_simulator.get_port_vlan("GW-CORE", "eth2")
    assert pv["vlan_id"] == 300
    assert pv["port_mode"] == "access"

    # Reset port back
    network_simulator.assign_port_vlan("GW-CORE", "eth2", vlan_id=1, port_mode="trunk", allowed_vlans=[1, 10, 20, 30, 40])

    # 6. DHCP Pool creation and in-memory lease simulation
    sim_pool = network_simulator.create_dhcp_pool(
        name="Standalone Sim Pool",
        subnet_cidr="10.88.0.0/24",
        gateway_ip="10.88.0.1",
        range_start="10.88.0.20",
        range_end="10.88.0.25"
    )
    assert sim_pool["subnet_cidr"] == "10.88.0.0/24"

    lease = network_simulator.request_dhcp_lease(
        pool_id=sim_pool["id"],
        mac_address="52:54:00:88:88:01",
        client_hostname="Sim-Node-1"
    )
    assert lease["ip_address"] == "10.88.0.20"
    assert lease["gateway_ip"] == "10.88.0.1"

    # Clean up simulated VLAN
    assert network_simulator.delete_vlan(300) is True


def test_network_simulator_l2_vlan_isolation():
    """
    Verifies that NetworkSimulator enforces 802.1Q L2 VLAN segmentation:
    Two connected nodes on different access VLANs cannot communicate directly at L2.
    """
    network_simulator.heal_all()

    # Create two simulated test nodes directly linked
    network_simulator.nodes["TEST-HOST-A"] = {
        "id": "TEST-HOST-A",
        "name": "Host A",
        "node_type": "pc",
        "ip_address": "10.99.1.10",
        "subnet_mask": "255.255.255.0",
        "gateway_ip": "10.99.1.1",
        "status": "online"
    }
    network_simulator.nodes["TEST-HOST-B"] = {
        "id": "TEST-HOST-B",
        "name": "Host B",
        "node_type": "pc",
        "ip_address": "10.99.1.20",
        "subnet_mask": "255.255.255.0",
        "gateway_ip": "10.99.1.1",
        "status": "online"
    }

    # Connect TEST-HOST-A to GW-CORE so it remains reachable in BFS
    network_simulator.links["LINK-CORE-A"] = {
        "id": "LINK-CORE-A",
        "source_node_id": "GW-CORE",
        "target_node_id": "TEST-HOST-A",
        "source_port_id": "eth3",
        "target_port_id": "eth1",
        "status": "healthy",
        "packet_loss_pct": 0.0,
        "latency_ms": 1.0,
        "jitter_ms": 0.1,
        "link_type": "ethernet"
    }

    # Connect TEST-HOST-A to TEST-HOST-B
    network_simulator.links["LINK-TEST-AB"] = {
        "id": "LINK-TEST-AB",
        "source_node_id": "TEST-HOST-A",
        "target_node_id": "TEST-HOST-B",
        "source_port_id": "eth0",
        "target_port_id": "eth0",
        "status": "healthy",
        "packet_loss_pct": 0.0,
        "latency_ms": 1.0,
        "jitter_ms": 0.1,
        "link_type": "ethernet"
    }
    network_simulator._init_node_ports("TEST-HOST-A")
    network_simulator._init_node_ports("TEST-HOST-B")
    network_simulator._refresh_port_connections_for_node("GW-CORE")
    network_simulator._refresh_port_connections_for_node("TEST-HOST-A")
    network_simulator._refresh_port_connections_for_node("TEST-HOST-B")
    network_simulator._recompute_reachability()

    try:
        # Case 1: Both ports in same VLAN 100 -> Route packet succeeds
        network_simulator.assign_port_vlan("TEST-HOST-A", "eth0", vlan_id=100, port_mode="access")
        network_simulator.assign_port_vlan("TEST-HOST-B", "eth0", vlan_id=100, port_mode="access")

        res_same_vlan = network_simulator.route_packet("TEST-HOST-A", "TEST-HOST-B")
        assert res_same_vlan["success"] is True

        # Case 2: Host B port moved to VLAN 200 -> L2 VLAN segmentation blocks traffic!
        network_simulator.assign_port_vlan("TEST-HOST-B", "eth0", vlan_id=200, port_mode="access")

        res_diff_vlan = network_simulator.route_packet("TEST-HOST-A", "TEST-HOST-B")
        assert res_diff_vlan["success"] is False
        assert "No Route to Host" in res_diff_vlan["status"]
    finally:
        # Cleanup
        network_simulator.remove_node("TEST-HOST-A")
        network_simulator.remove_node("TEST-HOST-B")
        if "LINK-CORE-A" in network_simulator.links:
            del network_simulator.links["LINK-CORE-A"]
        network_simulator.heal_all()


def test_network_simulator_l3_gateway_routing():
    """
    Verifies that NetworkSimulator enforces IP gateway routing across subnets:
    Nodes in remote subnets require a valid gateway on their local subnet.
    """
    network_simulator.heal_all()

    orig_ip = network_simulator.nodes["RTU-DMA1"].get("ip_address")
    orig_gw = network_simulator.nodes["RTU-DMA1"].get("gateway_ip")
    try:
        # Explicitly configure RTU-DMA1 on 10.0.1.0/24 without a gateway
        network_simulator.set_node_ip_config("RTU-DMA1", ip_address="10.0.1.10", subnet_mask="255.255.255.0", gateway_ip="")

        # RTU-DMA1 (10.0.1.10) tries to ping LORA-GW-01 (10.0.2.x) in a remote subnet
        res_no_gw = network_simulator.route_packet("RTU-DMA1", "LORA-GW-01")
        assert res_no_gw["success"] is False
        assert "No Route to Host" in res_no_gw["status"]
        assert "no default gateway" in res_no_gw["error"]

        # Configure an invalid gateway on the wrong subnet (192.168.99.1)
        network_simulator.set_node_ip_config("RTU-DMA1", ip_address="10.0.1.10", subnet_mask="255.255.255.0", gateway_ip="192.168.99.1")
        res_bad_gw = network_simulator.route_packet("RTU-DMA1", "LORA-GW-01")
        assert res_bad_gw["success"] is False
        assert "Destination Unreachable" in res_bad_gw["status"]
        assert "outside the local subnet" in res_bad_gw["error"]

        # Restore valid gateway on local subnet (10.0.1.1)
        network_simulator.set_node_ip_config("RTU-DMA1", ip_address="10.0.1.10", subnet_mask="255.255.255.0", gateway_ip="10.0.1.1")
        res_good_gw = network_simulator.route_packet("RTU-DMA1", "LORA-GW-01")
        assert res_good_gw["success"] is True
    finally:
        network_simulator.set_node_ip_config("RTU-DMA1", ip_address=orig_ip, gateway_ip=orig_gw)
        network_simulator.heal_all()


def test_simulator_package_exports():
    """Verifies that simulator package and simulator.subnet_engine export the module cleanly."""
    assert callable(simulator.calculate_subnet)
    assert callable(simulator.validate_ipv4)
    assert callable(simulator.divide_subnet)
    assert callable(simulator.validate_gateway_for_subnet)
    assert simulator.VlanDhcpService is not None
    assert simulator.network_simulator is not None
    assert simulator.SubnetEngine is not None

    res = simulator.calculate_subnet("192.168.50.1/24")
    assert res["network_address"] == "192.168.50.0"

    res_engine = SimSubnetEngine.calculate_subnet("192.168.50.1/24")
    assert res_engine["network_address"] == "192.168.50.0"

