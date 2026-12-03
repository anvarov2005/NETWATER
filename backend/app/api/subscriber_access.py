import json
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.models.audit import AuditLog
from backend.app.models.subscriber_access import OpticalOlt, OpticalPonPort, OpticalOnu
from backend.app.models.subscriber import Subscriber
from backend.app.models.building import Building, Apartment
from backend.app.api.auth import get_current_user, require_roles
from backend.app.services.optical_service import (
    optical_service,
    calculate_optical_budget
)
from backend.app.schemas.subscriber_access import (
    OpticalSummaryResponse,
    OpticalBudgetCalculationRequest,
    OpticalBudgetCalculationResponse,
    OltCreateRequest,
    OltUpdateRequest,
    OltResponse,
    PonPortCreateRequest,
    PonPortResponse,
    OnuCreateRequest,
    OnuUpdateRequest,
    OnuResponse,
    OnuDetailResponse,
    AssignSubscriberRequest,
    DisconnectSimulationRequest,
    AttenuationSimulationRequest,
    ConfigureOdnRelationshipRequest,
    OnuStatisticsResponse,
    OltStatisticsResponse,
    SimulationActionResult
)

router = APIRouter(prefix="/api/access", tags=["Subscriber Access Network (FTTH / GPON)"])


def format_onu_response(onu: OpticalOnu) -> dict:
    sub_name = onu.subscriber.full_name if onu.subscriber else None
    sub_acc = onu.subscriber.account_number if onu.subscriber else None
    bld_name = onu.building.name if onu.building else None
    wifi_conf = onu.get_wifi_config()

    return {
        "id": onu.id,
        "serial_number": onu.serial_number,
        "loid": onu.loid,
        "name": onu.name,
        "model": onu.model,
        "vendor": onu.vendor,
        "onu_type": onu.onu_type,
        "olt_id": onu.olt_id,
        "pon_port_id": onu.pon_port_id,
        "subscriber_id": onu.subscriber_id,
        "subscriber_name": sub_name,
        "subscriber_account": sub_acc,
        "building_id": onu.building_id,
        "building_name": bld_name,
        "apartment_id": onu.apartment_id,
        "fiber_distance_km": onu.fiber_distance_km,
        "splitter_ratio": onu.splitter_ratio,
        "rx_optical_power_dbm": onu.rx_optical_power_dbm,
        "tx_optical_power_dbm": onu.tx_optical_power_dbm,
        "optical_loss_db": onu.optical_loss_db,
        "added_attenuation_db": onu.added_attenuation_db,
        "status": onu.status,
        "ip_address": onu.ip_address,
        "mac_address": onu.mac_address,
        "ethernet_ports_count": len(onu.get_ethernet_ports()),
        "wifi_enabled": wifi_conf.get("enabled", True),
        "wifi_ssid": wifi_conf.get("ssid"),
        "wifi_clients": wifi_conf.get("connected_clients_count", 0),
        "is_simulated": True,
        "last_status_change": onu.last_status_change,
        "created_at": onu.created_at
    }


def format_onu_detail_response(onu: OpticalOnu) -> dict:
    base = format_onu_response(onu)
    budget = calculate_optical_budget(
        tx_power_dbm=onu.pon_port.tx_optical_power_dbm if onu.pon_port else 4.5,
        distance_km=onu.fiber_distance_km,
        splitter_ratio=onu.splitter_ratio,
        added_attenuation_db=onu.added_attenuation_db
    )
    base["ethernet_ports"] = onu.get_ethernet_ports()
    base["wifi_config"] = onu.get_wifi_config()
    base["signal_health"] = budget["signal_health"]
    base["signal_health_label"] = budget["signal_health_label"]
    base["signal_health_color"] = budget["signal_health_color"]
    return base


# ============================================================================
# Telemetry & Summary Endpoints
# ============================================================================

@router.get("/summary", response_model=OpticalSummaryResponse)
def get_access_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Returns global optical access telemetry: OLTs, PON ports, ONUs,
    capacity utilization, and signal level health distribution.
    """
    optical_service.ensure_default_optical_network(db)
    return optical_service.get_summary(db)


@router.get("/topology-tree")
def get_optical_topology_tree(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Returns the complete hierarchical FTTH / GPON distribution tree:
    OLT -> PON Port -> Optical Splitter -> Drop Fiber -> ONUs -> (Subscribers, Ethernet, Wi-Fi).
    """
    optical_service.ensure_default_optical_network(db)
    return optical_service.get_topology_tree(db)


@router.post("/calculate-budget", response_model=OpticalBudgetCalculationResponse)
def calculate_budget(
    req: OpticalBudgetCalculationRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Simulates optical link budget, distance attenuation, and received optical power.
    """
    return calculate_optical_budget(
        tx_power_dbm=req.tx_power_dbm,
        distance_km=req.distance_km,
        splitter_ratio=req.splitter_ratio,
        added_attenuation_db=req.added_attenuation_db
    )


# ============================================================================
# OLT Management Endpoints
# ============================================================================

@router.get("/olts", response_model=List[OltResponse])
def list_olts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Returns all configured virtual Optical Line Terminals (OLTs) and their PON ports.
    """
    optical_service.ensure_default_optical_network(db)
    olts = db.query(OpticalOlt).order_by(OpticalOlt.name.asc()).all()
    results = []
    for olt in olts:
        ports_data = []
        for p in olt.pon_ports:
            count = db.query(OpticalOnu).filter(OpticalOnu.pon_port_id == p.id).count()
            ports_data.append({
                "id": p.id,
                "olt_id": p.olt_id,
                "port_number": p.port_number,
                "transceiver_class": p.transceiver_class,
                "tx_optical_power_dbm": p.tx_optical_power_dbm,
                "rx_sensitivity_dbm": p.rx_sensitivity_dbm,
                "max_split_ratio": p.max_split_ratio,
                "admin_state": p.admin_state,
                "oper_state": p.oper_state,
                "registered_onus_count": count,
                "is_simulated": True
            })
        results.append({
            "id": olt.id,
            "name": olt.name,
            "model": olt.model,
            "vendor": olt.vendor,
            "management_ip": olt.management_ip,
            "mac_address": olt.mac_address,
            "location": olt.location,
            "district": olt.district,
            "total_pon_ports": olt.total_pon_ports,
            "status": olt.status,
            "uplink_bandwidth_gbps": olt.uplink_bandwidth_gbps,
            "pon_ports": ports_data,
            "is_simulated": True,
            "created_at": olt.created_at
        })
    return results


@router.post("/olts", response_model=OltResponse, status_code=status.HTTP_201_CREATED)
def create_olt(
    req: OltCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Creates a new virtual Optical Line Terminal (OLT) and initializes default PON ports.
    """
    optical_service.ensure_default_optical_network(db)
    olt_id = f"olt-{uuid.uuid4().hex[:8]}"

    new_olt = OpticalOlt(
        id=olt_id,
        name=req.name.strip(),
        model=req.model or "Huawei SmartAX MA5800-X7",
        vendor=req.vendor or "Huawei",
        management_ip=req.management_ip.strip(),
        mac_address=req.mac_address.strip(),
        location=req.location or "Central SCADA Optical Distribution Hub",
        district=req.district or "DMA-1 Central",
        total_pon_ports=req.total_pon_ports,
        status="online",
        uplink_bandwidth_gbps=req.uplink_bandwidth_gbps,
        is_simulated=True
    )
    db.add(new_olt)
    db.commit()

    # Initialize 4 default PON ports
    created_ports = []
    for i in range(1, 5):
        p_id = f"{olt_id}-pon{i}"
        port = OpticalPonPort(
            id=p_id,
            olt_id=olt_id,
            port_number=f"PON 1/{i}",
            transceiver_class="Class C+",
            tx_optical_power_dbm=4.5,
            rx_sensitivity_dbm=-32.0,
            max_split_ratio=64,
            admin_state="up",
            oper_state="up"
        )
        db.add(port)
        created_ports.append(port)
    db.commit()

    db.add(AuditLog(
        user_id=current_user.id,
        action="OLT_CREATE",
        operator=current_user.username,
        details=f"Created Virtual OLT '{new_olt.name}' ({new_olt.management_ip}) with 4 PON ports",
        entity_type="optical_olt",
        entity_id=new_olt.id
    ))
    db.commit()

    return {
        "id": new_olt.id,
        "name": new_olt.name,
        "model": new_olt.model,
        "vendor": new_olt.vendor,
        "management_ip": new_olt.management_ip,
        "mac_address": new_olt.mac_address,
        "location": new_olt.location,
        "district": new_olt.district,
        "total_pon_ports": new_olt.total_pon_ports,
        "status": new_olt.status,
        "uplink_bandwidth_gbps": new_olt.uplink_bandwidth_gbps,
        "pon_ports": [
            {
                "id": p.id,
                "olt_id": p.olt_id,
                "port_number": p.port_number,
                "transceiver_class": p.transceiver_class,
                "tx_optical_power_dbm": p.tx_optical_power_dbm,
                "rx_sensitivity_dbm": p.rx_sensitivity_dbm,
                "max_split_ratio": p.max_split_ratio,
                "admin_state": p.admin_state,
                "oper_state": p.oper_state,
                "registered_onus_count": 0,
                "is_simulated": True
            } for p in created_ports
        ],
        "is_simulated": True,
        "created_at": new_olt.created_at
    }


@router.put("/olts/{olt_id}", response_model=OltResponse)
def update_olt(
    olt_id: str,
    req: OltUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    olt = db.query(OpticalOlt).filter(OpticalOlt.id == olt_id).first()
    if not olt:
        raise HTTPException(status_code=404, detail="OLT not found")

    if req.name is not None:
        olt.name = req.name.strip()
    if req.management_ip is not None:
        olt.management_ip = req.management_ip.strip()
    if req.location is not None:
        olt.location = req.location.strip()
    if req.district is not None:
        olt.district = req.district.strip()
    if req.status is not None:
        olt.status = req.status
    if req.uplink_bandwidth_gbps is not None:
        olt.uplink_bandwidth_gbps = req.uplink_bandwidth_gbps

    db.commit()
    db.refresh(olt)
    return {
        "id": olt.id,
        "name": olt.name,
        "model": olt.model,
        "vendor": olt.vendor,
        "management_ip": olt.management_ip,
        "mac_address": olt.mac_address,
        "location": olt.location,
        "district": olt.district,
        "total_pon_ports": olt.total_pon_ports,
        "status": olt.status,
        "uplink_bandwidth_gbps": olt.uplink_bandwidth_gbps,
        "pon_ports": [],
        "is_simulated": True,
        "created_at": olt.created_at
    }


@router.delete("/olts/{olt_id}")
def delete_olt(
    olt_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin"]))
):
    olt = db.query(OpticalOlt).filter(OpticalOlt.id == olt_id).first()
    if not olt:
        raise HTTPException(status_code=404, detail="OLT not found")

    db.delete(olt)
    db.commit()
    return {"success": True, "message": f"Virtual OLT '{olt_id}' deleted."}


@router.post("/olts/{olt_id}/ports", response_model=PonPortResponse, status_code=status.HTTP_201_CREATED)
def create_pon_port(
    olt_id: str,
    req: PonPortCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    olt = db.query(OpticalOlt).filter(OpticalOlt.id == olt_id).first()
    if not olt:
        raise HTTPException(status_code=404, detail="OLT not found")

    port_id = f"{olt_id}-{req.port_number.replace(' ', '').replace('/', '_').lower()}"
    existing = db.query(OpticalPonPort).filter(OpticalPonPort.id == port_id).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Port '{req.port_number}' already exists on this OLT.")

    port = OpticalPonPort(
        id=port_id,
        olt_id=olt.id,
        port_number=req.port_number,
        transceiver_class=req.transceiver_class or "Class C+",
        tx_optical_power_dbm=req.tx_optical_power_dbm or 4.5,
        rx_sensitivity_dbm=req.rx_sensitivity_dbm or -32.0,
        max_split_ratio=req.max_split_ratio or 64,
        admin_state="up",
        oper_state="up"
    )
    db.add(port)
    db.commit()
    return {
        "id": port.id,
        "olt_id": port.olt_id,
        "port_number": port.port_number,
        "transceiver_class": port.transceiver_class,
        "tx_optical_power_dbm": port.tx_optical_power_dbm,
        "rx_sensitivity_dbm": port.rx_sensitivity_dbm,
        "max_split_ratio": port.max_split_ratio,
        "admin_state": port.admin_state,
        "oper_state": port.oper_state,
        "registered_onus_count": 0,
        "is_simulated": True
    }


@router.post("/ports/{port_id}/toggle")
def toggle_pon_port(
    port_id: str,
    admin_state: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Toggles a PON port state (UP/DOWN) and cascades to all subtending ONUs.
    """
    try:
        res = optical_service.toggle_pon_port(db, port_id, admin_state)
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ============================================================================
# ONU / ONT Management Endpoints
# ============================================================================

@router.get("/onus", response_model=List[OnuResponse])
def list_onus(
    status: Optional[str] = Query(None),
    olt_id: Optional[str] = Query(None),
    pon_port_id: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Lists all virtual ONUs with optical power, subscriber mappings, and filters.
    """
    optical_service.ensure_default_optical_network(db)
    query = db.query(OpticalOnu)

    if status:
        query = query.filter(OpticalOnu.status == status)
    if olt_id:
        query = query.filter(OpticalOnu.olt_id == olt_id)
    if pon_port_id:
        query = query.filter(OpticalOnu.pon_port_id == pon_port_id)
    if search:
        s = f"%{search}%"
        query = query.filter(
            (OpticalOnu.name.ilike(s)) |
            (OpticalOnu.serial_number.ilike(s)) |
            (OpticalOnu.loid.ilike(s))
        )

    onus = query.order_by(OpticalOnu.created_at.desc()).all()
    return [format_onu_response(u) for u in onus]


@router.post("/onus", response_model=OnuDetailResponse, status_code=status.HTTP_201_CREATED)
def register_onu(
    req: OnuCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Registers a new virtual Optical Network Unit (ONU) on an OLT PON port,
    calculating optical link attenuation and received signal power.
    """
    optical_service.ensure_default_optical_network(db)

    # Check serial number uniqueness
    existing = db.query(OpticalOnu).filter(OpticalOnu.serial_number == req.serial_number.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"ONU Serial Number '{req.serial_number}' is already registered.")

    # Validate port
    port = db.query(OpticalPonPort).filter(OpticalPonPort.id == req.pon_port_id).first()
    if not port:
        raise HTTPException(status_code=404, detail=f"PON Port '{req.pon_port_id}' not found.")

    # Calculate initial optical budget
    budget = calculate_optical_budget(
        tx_power_dbm=port.tx_optical_power_dbm,
        distance_km=req.fiber_distance_km,
        splitter_ratio=req.splitter_ratio or "1:32"
    )

    onu_id = f"onu-{uuid.uuid4().hex[:8]}"

    # Default 4 Ethernet ports
    eth_ports = [
        {"port": "GE1", "status": "up", "speed_mbps": 1000, "vlan_id": 40, "connected_device": "Resident PC"},
        {"port": "GE2", "status": "up", "speed_mbps": 1000, "vlan_id": 40, "connected_device": "Wi-Fi AP Router"},
        {"port": "GE3", "status": "down", "speed_mbps": 100, "vlan_id": 20, "connected_device": "Smart Water Meter"},
        {"port": "GE4", "status": "down", "speed_mbps": 100, "vlan_id": 1, "connected_device": "Unconnected"}
    ]

    # Default Wi-Fi configuration
    wifi_conf = {
        "enabled": True,
        "ssid": f"NETWATER-Fiber-{req.serial_number[-4:]}",
        "standards": "802.11ax (Wi-Fi 6) & 802.11ac",
        "bands": "2.4 GHz / 5.0 GHz Dual-Band",
        "channel_2g": 6,
        "channel_5g": 36,
        "channel_width": "80 MHz",
        "security": "WPA3-Personal / WPA2-PSK",
        "tx_power_percent": 100,
        "connected_clients_count": 2
    }

    onu = OpticalOnu(
        id=onu_id,
        serial_number=req.serial_number.strip().upper(),
        loid=req.loid.strip() if req.loid else None,
        name=req.name.strip(),
        model=req.model or "EchoLife EG8145V5 GPON ONT",
        vendor=req.vendor or "Huawei",
        onu_type=req.onu_type or "ftth_residential",
        olt_id=req.olt_id,
        pon_port_id=req.pon_port_id,
        subscriber_id=req.subscriber_id,
        building_id=req.building_id,
        apartment_id=req.apartment_id,
        fiber_distance_km=req.fiber_distance_km,
        splitter_ratio=req.splitter_ratio or "1:32",
        rx_optical_power_dbm=budget["rx_optical_power_dbm"],
        tx_optical_power_dbm=2.2,
        optical_loss_db=budget["total_optical_loss_db"],
        added_attenuation_db=0.0,
        status="online",
        ip_address=req.ip_address or "10.0.2.100",
        mac_address=req.mac_address or "52:54:00:88:01:01",
        ethernet_ports_json=json.dumps(eth_ports),
        wifi_config_json=json.dumps(wifi_conf),
        is_simulated=True
    )
    db.add(onu)
    db.commit()
    db.refresh(onu)

    db.add(AuditLog(
        user_id=current_user.id,
        action="ONU_REGISTER",
        operator=current_user.username,
        details=f"Registered ONU '{onu.name}' ({onu.serial_number}) on port {port.port_number} (Rx: {onu.rx_optical_power_dbm} dBm)",
        entity_type="optical_onu",
        entity_id=onu.id
    ))
    db.commit()

    return format_onu_detail_response(onu)


@router.get("/onus/{onu_id}", response_model=OnuDetailResponse)
def get_onu_detail(
    onu_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Returns complete details of an ONU, including Ethernet and Wi-Fi access configuration.
    """
    onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
    if not onu:
        raise HTTPException(status_code=404, detail="ONU not found")
    return format_onu_detail_response(onu)


@router.put("/onus/{onu_id}", response_model=OnuDetailResponse)
def update_onu(
    onu_id: str,
    req: OnuUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
    if not onu:
        raise HTTPException(status_code=404, detail="ONU not found")

    if req.name is not None:
        onu.name = req.name.strip()
    if req.model is not None:
        onu.model = req.model.strip()
    if req.onu_type is not None:
        onu.onu_type = req.onu_type.strip()
    if req.olt_id is not None:
        onu.olt_id = req.olt_id
    if req.pon_port_id is not None:
        onu.pon_port_id = req.pon_port_id
    if req.subscriber_id is not None:
        onu.subscriber_id = req.subscriber_id or None
    if req.building_id is not None:
        onu.building_id = req.building_id or None
    if req.apartment_id is not None:
        onu.apartment_id = req.apartment_id or None
    if req.splitter_ratio is not None:
        onu.splitter_ratio = req.splitter_ratio
    if req.fiber_distance_km is not None:
        onu.fiber_distance_km = req.fiber_distance_km
    if req.status is not None:
        onu.status = req.status

    # Recalculate optical budget
    port = db.query(OpticalPonPort).filter(OpticalPonPort.id == onu.pon_port_id).first()
    optical_service.recalculate_onu_power(onu, port)

    db.commit()
    db.refresh(onu)
    return format_onu_detail_response(onu)


@router.delete("/onus/{onu_id}")
def delete_onu(
    onu_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
    if not onu:
        raise HTTPException(status_code=404, detail="ONU not found")

    db.delete(onu)
    db.commit()
    return {"success": True, "message": f"ONU '{onu_id}' deleted."}


# ============================================================================
# Subscriber Assignment & Simulation Endpoints
# ============================================================================

@router.post("/onus/{onu_id}/assign-subscriber", response_model=OnuDetailResponse)
def assign_subscriber_to_onu(
    onu_id: str,
    req: AssignSubscriberRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Assigns an existing subscriber account to an ONU device.
    """
    onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
    if not onu:
        raise HTTPException(status_code=404, detail="ONU not found")

    sub = db.query(Subscriber).filter(Subscriber.id == req.subscriber_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Subscriber not found")

    onu.subscriber_id = sub.id
    if sub.apartment_id:
        onu.apartment_id = sub.apartment_id
        apt = db.query(Apartment).filter(Apartment.id == sub.apartment_id).first()
        if apt:
            onu.building_id = apt.building_id

    db.commit()
    db.refresh(onu)

    db.add(AuditLog(
        user_id=current_user.id,
        action="ONU_SUBSCRIBER_ASSIGN",
        operator=current_user.username,
        details=f"Assigned subscriber '{sub.full_name}' ({sub.account_number}) to ONU {onu.serial_number}",
        entity_type="optical_onu",
        entity_id=onu.id
    ))
    db.commit()

    return format_onu_detail_response(onu)


@router.post("/onus/{onu_id}/simulate-disconnect", response_model=SimulationActionResult)
def simulate_onu_disconnect(
    onu_id: str,
    req: DisconnectSimulationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Simulates optical disconnection (Loss of Signal / fiber cut or dying gasp).
    """
    try:
        res = optical_service.simulate_disconnect(db, onu_id, req.reason)
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/onus/{onu_id}/simulate-reconnect", response_model=SimulationActionResult)
def simulate_onu_reconnect(
    onu_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Simulates physical fiber repair, optical ranging, and GPON reconnection.
    """
    try:
        res = optical_service.simulate_reconnect(db, onu_id)
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/onus/{onu_id}/simulate-attenuation", response_model=SimulationActionResult)
def simulate_onu_attenuation(
    onu_id: str,
    req: AttenuationSimulationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Simulates optical degradation, micro-bends, or dirty optical connectors.
    """
    try:
        res = optical_service.simulate_attenuation(db, onu_id, req.added_attenuation_db)
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/onus/{onu_id}/configure-odn")
def configure_odn_relationship(
    onu_id: str,
    req: ConfigureOdnRelationshipRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Configures ODN optical distribution network parameters (PON port, fiber distance, splitter ratio, added attenuation).
    """
    try:
        res = optical_service.configure_odn_relationship(
            db=db,
            onu_id=onu_id,
            pon_port_id=req.pon_port_id,
            fiber_distance_km=req.fiber_distance_km,
            splitter_ratio=req.splitter_ratio,
            added_attenuation_db=req.added_attenuation_db
        )
        db.add(AuditLog(
            user_id=current_user.id,
            action="ONU_ODN_CONFIG",
            operator=current_user.username,
            details=f"Configured ODN relationship for ONU {onu_id}: Port={req.pon_port_id}, Dist={req.fiber_distance_km}km, Splitter={req.splitter_ratio}",
            entity_type="optical_onu",
            entity_id=onu_id
        ))
        db.commit()
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/onus/{onu_id}/statistics", response_model=OnuStatisticsResponse)
def get_onu_statistics(
    onu_id: str,
    db: Session = Depends(get_db)
):
    """
    Returns deep optical budget, link margins, packet counters, and wireless statistics for a virtual ONU.
    """
    try:
        return optical_service.get_onu_statistics(db, onu_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/olts/{olt_id}/statistics", response_model=OltStatisticsResponse)
def get_olt_statistics(
    olt_id: str,
    db: Session = Depends(get_db)
):
    """
    Returns operational statistics, split capacity utilization, and aggregate throughput for a virtual OLT.
    """
    try:
        return optical_service.get_olt_statistics(db, olt_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
