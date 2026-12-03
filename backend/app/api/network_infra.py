import uuid
import re
import json
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import or_, desc

from backend.app.database import get_db
from backend.app.models.network_infra import NetworkDevice, NetworkInterface, IPAddress, NetworkConnection
from backend.app.models.audit import AuditLog
from backend.app.models.user import User
from backend.app.api.auth import require_roles, get_current_user
from backend.app.services.security import record_audit_log

logger = logging.getLogger("netwater.network_infra")
router = APIRouter(prefix="/api/network-infra", tags=["Network Infrastructure Management"])

VALID_DEVICE_TYPES = ["router", "switch", "server", "pc", "access_point"]
VALID_DEVICE_STATUSES = ["online", "offline", "degraded", "maintenance"]

# MAC & IP validation regexes
MAC_REGEX = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})$")
IPV4_REGEX = re.compile(r"^(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$")


# -------------------------------------------------------------
# Pydantic Schemas
# -------------------------------------------------------------
class DeviceCreateRequest(BaseModel):
    id: Optional[str] = Field(None, max_length=50, description="Optional custom device ID (e.g. NET-RTR-03)")
    name: str = Field(..., min_length=2, max_length=100, description="Descriptive device name")
    device_type: str = Field(..., description="router, switch, server, pc, access_point")
    model: Optional[str] = Field(None, max_length=100)
    management_ip: Optional[str] = Field(None, description="IPv4 management address")
    mac_address: Optional[str] = Field(None, description="Hardware MAC address")
    port_count: int = Field(4, ge=1, le=48, description="Number of network interfaces/ports")
    location: Optional[str] = Field(None, max_length=100)
    status: str = Field("online", description="online, offline, degraded, maintenance")
    configuration: Optional[str] = Field(None, description="Device configuration template or script")
    building_id: Optional[str] = None


class DeviceUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    device_type: Optional[str] = None
    model: Optional[str] = None
    management_ip: Optional[str] = None
    mac_address: Optional[str] = None
    port_count: Optional[int] = Field(None, ge=1, le=48)
    location: Optional[str] = None
    status: Optional[str] = None
    configuration: Optional[str] = None
    building_id: Optional[str] = None


class DeviceConfigRequest(BaseModel):
    configuration: str


class DeviceStatusRequest(BaseModel):
    status: str


# -------------------------------------------------------------
# Configuration Templates Helper
# -------------------------------------------------------------
def generate_default_config(device_type: str, name: str, ip: str, mac: str) -> str:
    """Generates an authentic industrial network device configuration template."""
    hostname = name.lower().replace(" ", "-").replace("(", "").replace(")", "")
    if device_type == "router":
        return f"""! NETWATER Industrial Router Configuration
hostname {hostname}
!
ip routing
ip domain-name scada.netwater.local
!
interface GigabitEthernet0/0
 description Primary SCADA OT Gateway
 ip address {ip} 255.255.255.0
 duplex full
 speed 1000
 no shutdown
!
router ospf 1
 router-id {ip}
 network 10.0.0.0 0.255.255.255 area 0
!
line vty 0 4
 transport input ssh
 login local
!
end"""

    elif device_type == "switch":
        return f"""! Moxa/Hirschmann Managed Industrial Switch Configuration
hostname {hostname}
mac-address {mac}
!
vlan 10
 name SCADA_TELEMETRY
vlan 20
 name AMI_WATER_METERS
vlan 99
 name MANAGEMENT
!
interface vlan 99
 ip address {ip} 255.255.255.0
 no shutdown
!
spanning-tree mode rstp
spanning-tree priority 4096
!
port 1-4 trunk vlan 10,20,99
port 5-8 access vlan 10
!
end"""

    elif device_type == "server":
        return json.dumps({
            "hostname": hostname,
            "os": "Ubuntu 24.04 LTS (Industrial Real-Time Kernel)",
            "management_ip": ip,
            "mac_address": mac,
            "roles": ["SCADA Historian", "Time-Series Telemetry DB", "OPC-UA Server"],
            "network": {
                "interface": "eth0",
                "dhcp": False,
                "dns": ["10.0.0.1", "1.1.1.1"],
                "firewall": "ufw active, ports 8000, 502, 1883 open"
            },
            "services": ["postgresql.service", "mosquitto.service", "netwater-scada.service"]
        }, indent=2)

    elif device_type == "pc":
        return json.dumps({
            "hostname": hostname,
            "os": "SIMATIC Industrial OS / Windows 11 IoT Enterprise",
            "ip_address": ip,
            "mac_address": mac,
            "user": "operator_dispatcher",
            "autostart": ["NETWATER Web SCADA HMI", "Network Topology Supervisor"],
            "security": {
                "bitlocker": "enabled",
                "usb_lock": "enabled",
                "antivirus": "active"
            }
        }, indent=2)

    elif device_type == "access_point":
        return f"""# Ubiquiti / Cisco Industrial AP Configuration
sys.hostname={hostname}
sys.ip={ip}
sys.mac={mac}
radio.1.band=5GHz
radio.1.channel=36
radio.1.txpower=24
radio.1.ssid=NETWATER_OT_SECURE
radio.1.security=WPA3-Enterprise
radio.1.vlan=20
radio.2.band=2.4GHz
radio.2.ssid=NETWATER_METERS_AMR
radio.2.vlan=10
bridge.1.members=eth0,wlan0,wlan1
"""
    return f"# Virtual configuration for {name} ({device_type})"


def ensure_network_infra_schema(db: Session):
    """
    Ensures missing columns exist in SQLite and verifies baseline virtual devices
    covering all 5 categories (router, switch, server, pc, access_point).
    """
    # 1. Sync columns if needed via raw driver SQL
    try:
        bind = db.get_bind()
        with bind.connect() as conn:
            cols = [c[1] for c in conn.exec_driver_sql("PRAGMA table_info(network_devices)").fetchall()]
            if "management_ip" not in cols:
                conn.exec_driver_sql("ALTER TABLE network_devices ADD COLUMN management_ip VARCHAR(50)")
            if "mac_address" not in cols:
                conn.exec_driver_sql("ALTER TABLE network_devices ADD COLUMN mac_address VARCHAR(50)")
            if "port_count" not in cols:
                conn.exec_driver_sql("ALTER TABLE network_devices ADD COLUMN port_count INTEGER DEFAULT 4")
            if "configuration" not in cols:
                conn.exec_driver_sql("ALTER TABLE network_devices ADD COLUMN configuration TEXT")
            conn.commit()
    except Exception as e:
        logger.warning(f"Schema check error: {e}")

    # 2. Sync existing devices with IP and MAC from interfaces if missing
    devices = db.query(NetworkDevice).all()
    for d in devices:
        changed = False
        if not d.management_ip or not d.mac_address:
            if d.interfaces:
                first_if = d.interfaces[0]
                if not d.mac_address:
                    d.mac_address = first_if.mac_address
                    changed = True
                if not d.management_ip and first_if.ip_addresses:
                    d.management_ip = first_if.ip_addresses[0].ip_address
                    changed = True
            else:
                # Assign default virtual MAC & IP
                suffix = abs(hash(d.id)) % 250 + 2
                if not d.management_ip:
                    d.management_ip = f"10.0.1.{suffix}"
                    changed = True
                if not d.mac_address:
                    d.mac_address = f"52:54:00:10:{suffix:02x}:01"
                    changed = True

        if not d.port_count:
            d.port_count = len(d.interfaces) if d.interfaces else 4
            changed = True

        if not d.configuration:
            d.configuration = generate_default_config(d.device_type, d.name, d.management_ip, d.mac_address)
            changed = True

        if changed:
            db.add(d)

    # 3. Seed missing canonical device types (server, pc, access_point)
    canonical_samples = [
        {
            "id": "NET-CORE-RTR01",
            "name": "District SCADA Core Industrial Router",
            "device_type": "router",
            "model": "Cisco Catalyst Industrial IE-3400",
            "serial_number": "SN-RTR-CORE01",
            "management_ip": "10.0.0.1",
            "mac_address": "52:54:00:10:00:01",
            "port_count": 8,
            "location": "Central Dispatch Control Room - Rack 01",
            "status": "online"
        },
        {
            "id": "NET-SW-CORE01",
            "name": "Central SCADA Core Industrial Switch",
            "device_type": "switch",
            "model": "Moxa EDS-510E Managed Industrial Switch",
            "serial_number": "SN-SW-CORE01",
            "management_ip": "10.0.0.2",
            "mac_address": "52:54:00:20:00:01",
            "port_count": 16,
            "location": "Central Dispatch Control Room - Rack 01",
            "status": "online"
        },
        {
            "id": "NET-SRV-SCADA01",
            "name": "SCADA Central Historian & Telemetry Server",
            "device_type": "server",
            "model": "Dell PowerEdge R650 Industrial Server",
            "serial_number": "SN-SRV-SCADA01",
            "management_ip": "10.0.0.10",
            "mac_address": "52:54:00:30:00:01",
            "port_count": 4,
            "location": "Main Datacenter Server Room",
            "status": "online"
        },
        {
            "id": "NET-PC-DISP01",
            "name": "Central Dispatcher Workstation Console",
            "device_type": "pc",
            "model": "Siemens SIMATIC IPC647E Industrial PC",
            "serial_number": "SN-PC-DISP01",
            "management_ip": "10.0.0.50",
            "mac_address": "52:54:00:40:00:01",
            "port_count": 2,
            "location": "Dispatcher Room - Console Alpha",
            "status": "online"
        },
        {
            "id": "NET-AP-IND01",
            "name": "Pumping Station Industrial Wireless Access Point",
            "device_type": "access_point",
            "model": "Cisco Catalyst IW6300 Industrial Wi-Fi AP",
            "serial_number": "SN-AP-IND01",
            "management_ip": "10.0.0.100",
            "mac_address": "52:54:00:50:00:01",
            "port_count": 2,
            "location": "Booster Pumping Station PS-01 Mast",
            "status": "online"
        }
    ]

    for sample in canonical_samples:
        dev = db.query(NetworkDevice).filter(NetworkDevice.id == sample["id"]).first()
        if not dev:
            # Check MAC collision
            mac_candidate = sample["mac_address"]
            if db.query(NetworkInterface).filter(NetworkInterface.mac_address == mac_candidate).first():
                mac_candidate = f"52:54:{uuid.uuid4().hex[:2]}:{uuid.uuid4().hex[:2]}:{uuid.uuid4().hex[:2]}:01"

            new_dev = NetworkDevice(
                id=sample["id"],
                name=sample["name"],
                device_type=sample["device_type"],
                model=sample["model"],
                serial_number=sample["serial_number"],
                management_ip=sample["management_ip"],
                mac_address=mac_candidate,
                port_count=sample["port_count"],
                location=sample["location"],
                status=sample["status"],
                configuration=generate_default_config(sample["device_type"], sample["name"], sample["management_ip"], mac_candidate)
            )
            db.add(new_dev)
            db.commit()

            # Provision primary interface
            iface_id = f"IF-{sample['id']}-01"
            if not db.query(NetworkInterface).filter(NetworkInterface.id == iface_id).first():
                iface = NetworkInterface(
                    id=iface_id,
                    network_device_id=new_dev.id,
                    name="eth0" if sample["device_type"] != "access_point" else "wlan0",
                    mac_address=mac_candidate,
                    interface_type="ethernet_1g" if sample["device_type"] != "access_point" else "wifi",
                    speed_mbps=1000.0,
                    is_admin_up=True,
                    is_oper_up=True
                )
                db.add(iface)
                db.commit()

                ip_entry = IPAddress(
                    interface_id=iface.id,
                    ip_address=sample["management_ip"],
                    subnet_mask="255.255.255.0",
                    gateway="10.0.0.1",
                    is_primary=True
                )
                db.add(ip_entry)
                db.commit()

    db.commit()


# -------------------------------------------------------------
# Endpoints: CRUD, Search, Filters, Configuration, Events
# -------------------------------------------------------------
@router.get("/devices")
def list_network_devices(
    search: Optional[str] = Query(None, description="Search by name, model, IP, MAC, ID, location"),
    device_type: Optional[str] = Query(None, description="router, switch, server, pc, access_point"),
    status: Optional[str] = Query(None, description="online, offline, degraded, maintenance"),
    db: Session = Depends(get_db)
):
    """
    Returns virtual network devices filtered by search keyword, device type, and status.
    """
    ensure_network_infra_schema(db)

    query = db.query(NetworkDevice)

    # 1. Type filter
    if device_type and device_type.lower() != "all":
        query = query.filter(NetworkDevice.device_type == device_type.lower())

    # 2. Status filter
    if status and status.lower() != "all":
        query = query.filter(NetworkDevice.status == status.lower())

    # 3. Search query
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            or_(
                NetworkDevice.id.ilike(s),
                NetworkDevice.name.ilike(s),
                NetworkDevice.model.ilike(s),
                NetworkDevice.management_ip.ilike(s),
                NetworkDevice.mac_address.ilike(s),
                NetworkDevice.location.ilike(s),
                NetworkDevice.serial_number.ilike(s)
            )
        )

    devices = query.order_by(NetworkDevice.id.asc()).all()

    # Pre-aggregate stats
    all_devs = db.query(NetworkDevice).all()
    stats = {
        "total": len(all_devs),
        "online": sum(1 for d in all_devs if d.status == "online"),
        "offline": sum(1 for d in all_devs if d.status == "offline"),
        "degraded": sum(1 for d in all_devs if d.status == "degraded"),
        "maintenance": sum(1 for d in all_devs if d.status == "maintenance"),
        "by_type": {
            "router": sum(1 for d in all_devs if d.device_type == "router"),
            "switch": sum(1 for d in all_devs if d.device_type == "switch"),
            "server": sum(1 for d in all_devs if d.device_type == "server"),
            "pc": sum(1 for d in all_devs if d.device_type == "pc"),
            "access_point": sum(1 for d in all_devs if d.device_type == "access_point")
        }
    }

    results = []
    for d in devices:
        interfaces_list = []
        for iface in d.interfaces:
            ips = [ip.ip_address for ip in iface.ip_addresses]
            interfaces_list.append({
                "id": iface.id,
                "name": iface.name,
                "mac_address": iface.mac_address,
                "interface_type": iface.interface_type,
                "speed_mbps": iface.speed_mbps,
                "is_oper_up": iface.is_oper_up,
                "ip_addresses": ips
            })

        results.append({
            "id": d.id,
            "name": d.name,
            "device_type": d.device_type,
            "model": d.model or "Industrial Grade",
            "serial_number": d.serial_number,
            "management_ip": d.management_ip or "--",
            "mac_address": d.mac_address or "--",
            "port_count": d.port_count or max(len(interfaces_list), 4),
            "location": d.location or "Municipal OT Infrastructure",
            "status": d.status,
            "cpu_utilization": d.cpu_utilization,
            "memory_utilization": d.memory_utilization,
            "configuration": d.configuration or "",
            "interfaces": interfaces_list,
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "updated_at": d.updated_at.isoformat() if d.updated_at else None
        })

    return {
        "devices": results,
        "count": len(results),
        "stats": stats
    }


@router.get("/devices/{device_id}")
def get_network_device_detail(device_id: str, db: Session = Depends(get_db)):
    """
    Returns full details, ports, configuration, and event history for a device.
    """
    ensure_network_infra_schema(db)
    dev = db.query(NetworkDevice).filter(NetworkDevice.id == device_id).first()
    if not dev:
        raise HTTPException(status_code=404, detail=f"Qurilma topilmadi: {device_id}")

    interfaces_list = []
    for iface in dev.interfaces:
        ips = [ip.ip_address for ip in iface.ip_addresses]
        interfaces_list.append({
            "id": iface.id,
            "name": iface.name,
            "mac_address": iface.mac_address,
            "interface_type": iface.interface_type,
            "speed_mbps": iface.speed_mbps,
            "is_oper_up": iface.is_oper_up,
            "ip_addresses": ips
        })

    # Fetch event history from AuditLog
    events = db.query(AuditLog).filter(
        or_(
            AuditLog.entity_id == device_id,
            AuditLog.details.ilike(f"%{device_id}%")
        )
    ).order_by(desc(AuditLog.timestamp)).limit(20).all()

    events_data = []
    for ev in events:
        events_data.append({
            "id": ev.id,
            "timestamp": ev.timestamp.isoformat() if ev.timestamp else None,
            "operator": ev.operator or "SYSTEM",
            "action": ev.action,
            "details": ev.details or "",
            "status": ev.status or "success"
        })

    return {
        "id": dev.id,
        "name": dev.name,
        "device_type": dev.device_type,
        "model": dev.model,
        "serial_number": dev.serial_number,
        "management_ip": dev.management_ip,
        "mac_address": dev.mac_address,
        "port_count": dev.port_count,
        "location": dev.location,
        "status": dev.status,
        "cpu_utilization": dev.cpu_utilization,
        "memory_utilization": dev.memory_utilization,
        "configuration": dev.configuration or "",
        "interfaces": interfaces_list,
        "events": events_data,
        "created_at": dev.created_at.isoformat() if dev.created_at else None,
        "updated_at": dev.updated_at.isoformat() if dev.updated_at else None
    }


@router.post("/devices", status_code=status.HTTP_201_CREATED)
def create_network_device(
    data: DeviceCreateRequest,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Creates a new virtual network device with interfaces and configuration.
    Validates device type and network parameters.
    """
    ensure_network_infra_schema(db)
    client_ip = request.client.host if request.client else "127.0.0.1"

    d_type = data.device_type.lower()
    if d_type not in VALID_DEVICE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Noto'g'ri qurilma turi: '{data.device_type}'. Ruxsat etilganlar: {VALID_DEVICE_TYPES}"
        )

    # Generate device ID if not specified
    type_prefixes = {
        "router": "RTR",
        "switch": "SW",
        "server": "SRV",
        "pc": "PC",
        "access_point": "AP"
    }
    dev_id = data.id.strip().upper() if data.id else f"NET-{type_prefixes.get(d_type, 'DEV')}-{uuid.uuid4().hex[:6].upper()}"

    # Check ID uniqueness
    if db.query(NetworkDevice).filter(NetworkDevice.id == dev_id).first():
        raise HTTPException(status_code=400, detail=f"Bunday ID li qurilma mavjud: {dev_id}")

    # Generate MAC & IP if not provided, ensuring uniqueness
    suffix = abs(hash(dev_id)) % 240 + 10

    if data.mac_address:
        mac = data.mac_address.strip()
        if db.query(NetworkDevice).filter(NetworkDevice.mac_address == mac).first() or \
           db.query(NetworkInterface).filter(NetworkInterface.mac_address == mac).first():
            raise HTTPException(status_code=400, detail=f"MAC manzil '{mac}' allaqachon mavjud.")
    else:
        mac = f"52:54:00:10:{suffix:02x}:01"
        while db.query(NetworkDevice).filter(NetworkDevice.mac_address == mac).first() or \
              db.query(NetworkInterface).filter(NetworkInterface.mac_address == mac).first():
            rand_bytes = uuid.uuid4().hex[:6]
            mac = f"52:54:{rand_bytes[:2]}:{rand_bytes[2:4]}:{rand_bytes[4:]}:01"

    if data.management_ip:
        ip = data.management_ip.strip()
        if db.query(IPAddress).filter(IPAddress.ip_address == ip).first():
            raise HTTPException(status_code=400, detail=f"Boshqaruv IP manzili '{ip}' allaqachon boshqa qurilmaga biriktirilgan.")
    else:
        ip = f"10.0.5.{suffix}"
        octet = suffix
        while db.query(IPAddress).filter(IPAddress.ip_address == ip).first():
            octet = (octet + 1) % 250 + 2
            ip = f"10.0.5.{octet}"

    serial = f"SN-{dev_id}-{uuid.uuid4().hex[:4].upper()}"

    # Config template
    config = data.configuration if data.configuration else generate_default_config(d_type, data.name, ip, mac)

    new_device = NetworkDevice(
        id=dev_id,
        name=data.name.strip(),
        device_type=d_type,
        model=data.model.strip() if data.model else f"Virtual {d_type.capitalize()} Appliance",
        serial_number=serial,
        management_ip=ip,
        mac_address=mac,
        port_count=data.port_count,
        location=data.location.strip() if data.location else "Industrial OT Network",
        status=data.status if data.status in VALID_DEVICE_STATUSES else "online",
        configuration=config,
        building_id=data.building_id
    )

    db.add(new_device)
    db.commit()
    db.refresh(new_device)

    # Provision interfaces for the device
    for port_idx in range(min(data.port_count, 8)):
        if_name = "wlan0" if (d_type == "access_point" and port_idx == 0) else f"eth{port_idx}"
        rand_bytes = uuid.uuid4().hex[:6]
        if_mac = f"52:54:{rand_bytes[:2]}:{rand_bytes[2:4]}:{rand_bytes[4:]}:{(port_idx + 1):02x}"
        while db.query(NetworkInterface).filter(NetworkInterface.mac_address == if_mac).first():
            rand_bytes = uuid.uuid4().hex[:6]
            if_mac = f"52:54:{rand_bytes[:2]}:{rand_bytes[2:4]}:{rand_bytes[4:]}:{(port_idx + 1):02x}"
        iface = NetworkInterface(
            id=f"IF-{dev_id}-{port_idx:02d}",
            network_device_id=dev_id,
            name=if_name,
            mac_address=if_mac,
            interface_type="wifi" if if_name.startswith("wlan") else "ethernet_1g",
            speed_mbps=1000.0,
            is_admin_up=True,
            is_oper_up=(data.status == "online")
        )
        db.add(iface)
        db.commit()

        if port_idx == 0:
            ip_obj = IPAddress(
                interface_id=iface.id,
                ip_address=ip,
                subnet_mask="255.255.255.0",
                gateway="10.0.0.1",
                is_primary=True
            )
            db.add(ip_obj)
            db.commit()

    record_audit_log(
        db=db,
        action="NETWORK_DEVICE_CREATED",
        operator=current_user.username,
        status="success",
        details=f"Created virtual network device {dev_id} ({data.name}, {d_type}, IP: {ip})",
        entity_type="network_device",
        entity_id=dev_id,
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {
        "success": True,
        "message": f"Virtual tarmoq qurilmasi {dev_id} muvaffaqiyatli yaratildi.",
        "id": new_device.id,
        "device": {
            "id": new_device.id,
            "name": new_device.name,
            "device_type": new_device.device_type,
            "model": new_device.model,
            "management_ip": new_device.management_ip,
            "mac_address": new_device.mac_address,
            "status": new_device.status,
            "port_count": new_device.port_count
        }
    }


@router.put("/devices/{device_id}")
def update_network_device(
    device_id: str,
    data: DeviceUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Updates virtual network device attributes, management IP, model, status, and config.
    """
    ensure_network_infra_schema(db)
    client_ip = request.client.host if request.client else "127.0.0.1"

    dev = db.query(NetworkDevice).filter(NetworkDevice.id == device_id).first()
    if not dev:
        raise HTTPException(status_code=404, detail=f"Qurilma topilmadi: {device_id}")

    if data.device_type:
        d_type = data.device_type.lower()
        if d_type not in VALID_DEVICE_TYPES:
            raise HTTPException(status_code=400, detail="Noto'g'ri qurilma turi")
        dev.device_type = d_type

    if data.name is not None:
        dev.name = data.name.strip()
    if data.model is not None:
        dev.model = data.model.strip()
    if data.location is not None:
        dev.location = data.location.strip()
    if data.status is not None:
        if data.status in VALID_DEVICE_STATUSES:
            dev.status = data.status
    if data.port_count is not None:
        dev.port_count = data.port_count
    if data.configuration is not None:
        dev.configuration = data.configuration

    # Management IP update
    if data.management_ip is not None:
        dev.management_ip = data.management_ip.strip()
        if dev.interfaces and dev.interfaces[0].ip_addresses:
            dev.interfaces[0].ip_addresses[0].ip_address = data.management_ip.strip()

    # MAC Address update
    if data.mac_address is not None:
        dev.mac_address = data.mac_address.strip()
        if dev.interfaces:
            dev.interfaces[0].mac_address = data.mac_address.strip()

    dev.updated_at = datetime.now(timezone.utc)
    db.commit()

    record_audit_log(
        db=db,
        action="NETWORK_DEVICE_UPDATED",
        operator=current_user.username,
        status="success",
        details=f"Updated network device {device_id} ({dev.name}, Status: {dev.status})",
        entity_type="network_device",
        entity_id=device_id,
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {
        "success": True,
        "message": f"Qurilma {device_id} muvaffaqiyatli yangilandi.",
        "device": {
            "id": dev.id,
            "name": dev.name,
            "device_type": dev.device_type,
            "model": dev.model,
            "management_ip": dev.management_ip,
            "mac_address": dev.mac_address,
            "status": dev.status,
            "port_count": dev.port_count
        }
    }


@router.delete("/devices/{device_id}")
def delete_network_device(
    device_id: str,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Deletes a virtual network device and cleans up its ports and interfaces.
    """
    ensure_network_infra_schema(db)
    client_ip = request.client.host if request.client else "127.0.0.1"

    dev = db.query(NetworkDevice).filter(NetworkDevice.id == device_id).first()
    if not dev:
        raise HTTPException(status_code=404, detail=f"Qurilma topilmadi: {device_id}")

    dev_name = dev.name
    dev_type = dev.device_type

    db.delete(dev)
    db.commit()

    record_audit_log(
        db=db,
        action="NETWORK_DEVICE_DELETED",
        operator=current_user.username,
        status="success",
        details=f"Deleted virtual network device {device_id} ({dev_name}, {dev_type})",
        entity_type="network_device",
        entity_id=device_id,
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {
        "success": True,
        "message": f"Virtual qurilma '{device_id}' ({dev_name}) muvaffaqiyatli o'chirildi."
    }


@router.get("/devices/{device_id}/events")
def get_device_event_history(device_id: str, db: Session = Depends(get_db)):
    """
    Returns audit trail and state change events specifically for this device.
    """
    events = db.query(AuditLog).filter(
        or_(
            AuditLog.entity_id == device_id,
            AuditLog.details.ilike(f"%{device_id}%")
        )
    ).order_by(desc(AuditLog.timestamp)).limit(30).all()

    results = []
    for ev in events:
        results.append({
            "id": ev.id,
            "timestamp": ev.timestamp.isoformat() if ev.timestamp else None,
            "operator": ev.operator or "SYSTEM",
            "action": ev.action,
            "details": ev.details or "",
            "status": ev.status or "success"
        })

    return {
        "device_id": device_id,
        "count": len(results),
        "events": results
    }


@router.put("/devices/{device_id}/configuration")
def update_device_configuration(
    device_id: str,
    data: DeviceConfigRequest,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Saves device configuration (VLANs, routing, SSID, access policies).
    """
    dev = db.query(NetworkDevice).filter(NetworkDevice.id == device_id).first()
    if not dev:
        raise HTTPException(status_code=404, detail=f"Qurilma topilmadi: {device_id}")

    dev.configuration = data.configuration
    dev.updated_at = datetime.now(timezone.utc)
    db.commit()

    client_ip = request.client.host if request.client else "127.0.0.1"
    record_audit_log(
        db=db,
        action="NETWORK_DEVICE_CONFIG_UPDATED",
        operator=current_user.username,
        status="success",
        details=f"Configuration script updated for {device_id} ({dev.name})",
        entity_type="network_device",
        entity_id=device_id,
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {
        "success": True,
        "message": f"Qurilma {device_id} konfiguratsiyasi saqlandi.",
        "configuration": dev.configuration
    }


@router.get("/device-types")
def get_supported_device_types():
    """
    Returns metadata for the 5 supported virtual network equipment types.
    """
    return [
        {
            "type": "router",
            "name_uz": "Sanoat Marshrutizatori (Router)",
            "name_ru": "Промышленный маршрутизатор (Router)",
            "default_ports": 8,
            "models": ["Cisco Catalyst Industrial IE-3400", "MikroTik CCR2004-16G-2S+", "Advantech ICR-4453 5G Router"]
        },
        {
            "type": "switch",
            "name_uz": "Boshqariladigan Kommutator (Switch)",
            "name_ru": "Управляемый коммутатор (Switch)",
            "default_ports": 16,
            "models": ["Moxa EDS-510E Managed Switch", "Hirschmann RS20 Industrial Switch", "Cisco Catalyst IE-2000"]
        },
        {
            "type": "server",
            "name_uz": "SCADA / Telemetriya Serveri (Server)",
            "name_ru": "Сервер телеметрии и SCADA (Server)",
            "default_ports": 4,
            "models": ["Dell PowerEdge R650 SCADA Host", "HPE ProLiant DL360 Gen10", "Advantech SKY-7221 Industrial Server"]
        },
        {
            "type": "pc",
            "name_uz": "Dispecher Ishchi Stansiyasi (PC)",
            "name_ru": "Рабочая станция диспетчера (PC)",
            "default_ports": 2,
            "models": ["Siemens SIMATIC IPC647E Industrial PC", "Advantech UNO-3483 Workstation", "Dell Precision 3660 SCADA Workstation"]
        },
        {
            "type": "access_point",
            "name_uz": "Simsiz Tarmoq Kirish Nuqtasi (Access Point)",
            "name_ru": "Беспроводная точка доступа (Access Point)",
            "default_ports": 2,
            "models": ["Cisco Catalyst IW6300 Industrial AP", "Ubiquiti UniFi Industrial AP-AC", "Moxa AWK-3131A Outdoor AP"]
        }
    ]
