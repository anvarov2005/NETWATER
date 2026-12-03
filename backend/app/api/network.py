import uuid
import json
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Body, Depends, Request, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from backend.app.database import get_db, Base
from backend.app.models.network import (
    NetworkNode, NetworkLink, NetworkTopologyPreset, NetworkEvent,
    NetworkVlan, DhcpPool, DhcpLease
)
from backend.app.models.user import User
from backend.app.models.audit import AuditLog
from backend.app.schemas.network import (
    NetworkNodeOut, NetworkLinkOut, NetworkStatusSummary, NetworkLinkUpdate,
    NodeCreateRequest, NodeUpdateRequest, LinkCreateRequest, LinkUpdateRequest,
    LayoutBatchUpdateRequest, PresetCreateRequest,
    PingSimulationRequest, PingSimulationResponse,
    TracerouteRequest, TracerouteResponse,
    DeviceRestartRequest, DeviceRestartResponse,
    PortStatusResponse, PortStatusItem, PortToggleRequest,
    IPConfigRequest, ScenarioItem, ScenarioExecuteRequest, ScenarioExecuteResponse,
    NetworkEventOut,
    SubnetCalculateRequest, SubnetCalculateResponse,
    SubnetDivisionRequest, GatewayValidationRequest, GatewayValidationResponse,
    VlanCreateRequest, VlanUpdateRequest, VlanResponse,
    PortVlanAssignRequest, PortVlanAssignResponse,
    DhcpPoolCreateRequest, DhcpPoolResponse,
    DhcpLeaseRequest, DhcpLeaseResponse
)
from backend.app.services.network_engine import network_simulator
from backend.app.services.subnet_service import (
    validate_ipv4, calculate_subnet, divide_subnet, validate_gateway_for_subnet,
    VlanDhcpService
)
from backend.app.api.auth import require_roles, get_current_user
from backend.app.services.security import record_audit_log

logger = logging.getLogger("netwater.network_api")
router = APIRouter(prefix="/api/network", tags=["Network Simulator & Topology Editor"])


def ensure_network_topology_schema(db: Session):
    """
    Ensures network_topology_presets and network_events tables exist,
    migrates any missing schema columns, and seeds built-in presets if empty.
    """
    try:
        bind = db.get_bind()
        Base.metadata.create_all(bind=bind, tables=[
            NetworkTopologyPreset.__table__,
            NetworkEvent.__table__,
            NetworkVlan.__table__,
            DhcpPool.__table__,
            DhcpLease.__table__
        ])

        # Seed default VLANs and DHCP pools if empty
        VlanDhcpService.ensure_default_vlans_and_pools(db)

        # Ensure sqlite columns exist in network_nodes
        with bind.connect() as conn:
            res_n = conn.exec_driver_sql("PRAGMA table_info(network_nodes)").fetchall()
            existing_cols = {row[1] for row in res_n}
            if "subnet_mask" not in existing_cols:
                conn.exec_driver_sql("ALTER TABLE network_nodes ADD COLUMN subnet_mask VARCHAR(50) DEFAULT '255.255.255.0'")
            if "gateway_ip" not in existing_cols:
                conn.exec_driver_sql("ALTER TABLE network_nodes ADD COLUMN gateway_ip VARCHAR(50) DEFAULT '10.0.0.1'")
            if "ports_config" not in existing_cols:
                conn.exec_driver_sql("ALTER TABLE network_nodes ADD COLUMN ports_config TEXT")

            res_l = conn.exec_driver_sql("PRAGMA table_info(network_links)").fetchall()
            existing_lcols = {row[1] for row in res_l}
            if "source_port_id" not in existing_lcols:
                conn.exec_driver_sql("ALTER TABLE network_links ADD COLUMN source_port_id VARCHAR(30) DEFAULT 'eth0'")
            if "target_port_id" not in existing_lcols:
                conn.exec_driver_sql("ALTER TABLE network_links ADD COLUMN target_port_id VARCHAR(30) DEFAULT 'eth0'")
            conn.commit()
    except Exception as e:
        logger.warning(f"Schema verify warning: {e}")

    # Seed initial presets if table is empty
    count = db.query(NetworkTopologyPreset).count()
    if count == 0:
        # Preset 1: Default SCADA Core (9 nodes)
        nodes_p1 = [
            {"id": "GW-CORE", "name": "Central SCADA Master Gateway", "node_type": "gateway", "ip_address": "10.0.0.1", "mac_address": "52:54:00:12:34:01", "pos_x": 480, "pos_y": 70, "status": "online"},
            {"id": "RTR-SUB01", "name": "Intake & DMA-1 Substation Router", "node_type": "router", "ip_address": "10.0.1.1", "mac_address": "52:54:00:12:34:02", "pos_x": 260, "pos_y": 180, "status": "online"},
            {"id": "RTR-SUB02", "name": "Industrial & Residential Substation Router", "node_type": "router", "ip_address": "10.0.2.1", "mac_address": "52:54:00:12:34:03", "pos_x": 700, "pos_y": 180, "status": "online"},
            {"id": "RTU-INTAKE", "name": "Intake Station RTU / PLC", "node_type": "rtu", "ip_address": "10.0.1.10", "mac_address": "52:54:00:12:34:10", "pos_x": 120, "pos_y": 300, "status": "online"},
            {"id": "RTU-DMA1", "name": "DMA-1 Center District RTU", "node_type": "rtu", "ip_address": "10.0.1.20", "mac_address": "52:54:00:12:34:20", "pos_x": 340, "pos_y": 300, "status": "online"},
            {"id": "RTU-DMA2", "name": "DMA-2 Industrial District RTU", "node_type": "rtu", "ip_address": "10.0.2.10", "mac_address": "52:54:00:12:34:30", "pos_x": 580, "pos_y": 300, "status": "online"},
            {"id": "RTU-RES1", "name": "Residential District Booster RTU", "node_type": "rtu", "ip_address": "10.0.2.20", "mac_address": "52:54:00:12:34:40", "pos_x": 820, "pos_y": 300, "status": "online"},
            {"id": "LORA-REP01", "name": "Substation Wireless Mesh Repeater", "node_type": "access_point", "ip_address": "10.0.2.50", "mac_address": "52:54:00:12:34:50", "pos_x": 740, "pos_y": 420, "status": "online"},
            {"id": "LORA-REP02", "name": "Canal Intake LoRa Gateway", "node_type": "access_point", "ip_address": "10.0.1.50", "mac_address": "52:54:00:12:34:60", "pos_x": 200, "pos_y": 420, "status": "online"}
        ]
        links_p1 = [
            {"id": "LINK-01", "source_node_id": "GW-CORE", "target_node_id": "RTR-SUB01", "link_type": "fiber", "bandwidth_kbps": 100000.0, "latency_ms": 1.2, "status": "healthy"},
            {"id": "LINK-02", "source_node_id": "GW-CORE", "target_node_id": "RTR-SUB02", "link_type": "fiber", "bandwidth_kbps": 100000.0, "latency_ms": 1.4, "status": "healthy"},
            {"id": "LINK-03", "source_node_id": "RTR-SUB01", "target_node_id": "RTU-INTAKE", "link_type": "ethernet", "bandwidth_kbps": 10000.0, "latency_ms": 4.5, "status": "healthy"},
            {"id": "LINK-04", "source_node_id": "RTR-SUB01", "target_node_id": "RTU-DMA1", "link_type": "ethernet", "bandwidth_kbps": 10000.0, "latency_ms": 5.2, "status": "healthy"},
            {"id": "LINK-05", "source_node_id": "RTR-SUB02", "target_node_id": "RTU-DMA2", "link_type": "ethernet", "bandwidth_kbps": 10000.0, "latency_ms": 4.8, "status": "healthy"},
            {"id": "LINK-06", "source_node_id": "RTR-SUB02", "target_node_id": "RTU-RES1", "link_type": "ethernet", "bandwidth_kbps": 10000.0, "latency_ms": 5.0, "status": "healthy"},
            {"id": "LINK-07", "source_node_id": "RTU-RES1", "target_node_id": "LORA-REP01", "link_type": "wireless", "bandwidth_kbps": 250.0, "latency_ms": 42.0, "status": "healthy"},
            {"id": "LINK-08", "source_node_id": "RTU-INTAKE", "target_node_id": "LORA-REP02", "link_type": "wireless", "bandwidth_kbps": 250.0, "latency_ms": 38.0, "status": "healthy"},
            {"id": "LINK-09", "source_node_id": "RTR-SUB01", "target_node_id": "RTR-SUB02", "link_type": "fiber", "bandwidth_kbps": 50000.0, "latency_ms": 3.1, "status": "healthy"}
        ]
        p1 = NetworkTopologyPreset(
            id="preset-scada-default",
            name="Birlamchi SCADA Magistrali (Default Core)",
            description="Standart 9 tugunli markaziy SCADA OT topologiyasi: Shlyuz, marshrutizatorlar va RTU kontrollerlar.",
            topology_data=json.dumps({"nodes": nodes_p1, "links": links_p1}),
            is_default=True
        )
        db.add(p1)

        # Preset 2: Redundant Ring Topology
        nodes_p2 = [
            {"id": "RTR-CORE-A", "name": "Core Router Alpha (OSPF)", "node_type": "router", "ip_address": "10.0.0.1", "mac_address": "52:54:00:AA:00:01", "pos_x": 350, "pos_y": 80, "status": "online"},
            {"id": "RTR-CORE-B", "name": "Core Router Bravo (Backup)", "node_type": "router", "ip_address": "10.0.0.2", "mac_address": "52:54:00:AA:00:02", "pos_x": 650, "pos_y": 80, "status": "online"},
            {"id": "SW-RING-01", "name": "Industrial Switch 01 (North Ring)", "node_type": "switch", "ip_address": "10.0.1.1", "mac_address": "52:54:00:BB:00:01", "pos_x": 180, "pos_y": 240, "status": "online"},
            {"id": "SW-RING-02", "name": "Industrial Switch 02 (Center Ring)", "node_type": "switch", "ip_address": "10.0.1.2", "mac_address": "52:54:00:BB:00:02", "pos_x": 500, "pos_y": 240, "status": "online"},
            {"id": "SW-RING-03", "name": "Industrial Switch 03 (South Ring)", "node_type": "switch", "ip_address": "10.0.1.3", "mac_address": "52:54:00:BB:00:03", "pos_x": 820, "pos_y": 240, "status": "online"},
            {"id": "SRV-SCADA-01", "name": "SCADA Host Primary Server", "node_type": "server", "ip_address": "10.0.2.10", "mac_address": "52:54:00:CC:00:01", "pos_x": 220, "pos_y": 400, "status": "online"},
            {"id": "SRV-HISTORIAN", "name": "Telemetry Historian DB Server", "node_type": "server", "ip_address": "10.0.2.11", "mac_address": "52:54:00:CC:00:02", "pos_x": 420, "pos_y": 400, "status": "online"},
            {"id": "PC-DISP-01", "name": "Main Dispatcher Workstation", "node_type": "pc", "ip_address": "10.0.3.10", "mac_address": "52:54:00:DD:00:01", "pos_x": 600, "pos_y": 400, "status": "online"},
            {"id": "AP-WIFI-01", "name": "Station Wireless Access Point", "node_type": "access_point", "ip_address": "10.0.4.1", "mac_address": "52:54:00:EE:00:01", "pos_x": 800, "pos_y": 400, "status": "online"}
        ]
        links_p2 = [
            {"id": "RING-L01", "source_node_id": "RTR-CORE-A", "target_node_id": "RTR-CORE-B", "link_type": "fiber", "bandwidth_kbps": 100000.0, "latency_ms": 0.8, "status": "healthy"},
            {"id": "RING-L02", "source_node_id": "RTR-CORE-A", "target_node_id": "SW-RING-01", "link_type": "fiber", "bandwidth_kbps": 100000.0, "latency_ms": 1.1, "status": "healthy"},
            {"id": "RING-L03", "source_node_id": "RTR-CORE-B", "target_node_id": "SW-RING-03", "link_type": "fiber", "bandwidth_kbps": 100000.0, "latency_ms": 1.2, "status": "healthy"},
            {"id": "RING-L04", "source_node_id": "SW-RING-01", "target_node_id": "SW-RING-02", "link_type": "fiber", "bandwidth_kbps": 100000.0, "latency_ms": 1.5, "status": "healthy"},
            {"id": "RING-L05", "source_node_id": "SW-RING-02", "target_node_id": "SW-RING-03", "link_type": "fiber", "bandwidth_kbps": 100000.0, "latency_ms": 1.4, "status": "healthy"},
            {"id": "RING-L06", "source_node_id": "SW-RING-01", "target_node_id": "SRV-SCADA-01", "link_type": "ethernet", "bandwidth_kbps": 10000.0, "latency_ms": 3.2, "status": "healthy"},
            {"id": "RING-L07", "source_node_id": "SW-RING-02", "target_node_id": "SRV-HISTORIAN", "link_type": "ethernet", "bandwidth_kbps": 10000.0, "latency_ms": 3.0, "status": "healthy"},
            {"id": "RING-L08", "source_node_id": "SW-RING-02", "target_node_id": "PC-DISP-01", "link_type": "ethernet", "bandwidth_kbps": 10000.0, "latency_ms": 3.5, "status": "healthy"},
            {"id": "RING-L09", "source_node_id": "SW-RING-03", "target_node_id": "AP-WIFI-01", "link_type": "ethernet", "bandwidth_kbps": 10000.0, "latency_ms": 4.1, "status": "healthy"}
        ]
        p2 = NetworkTopologyPreset(
            id="preset-ring-redundant",
            name="Halqasimon OSPF Zaxira (Redundant Ring)",
            description="Ikkita asosiy router va 3 ta kommutatordan tashkil topgan yuqori ishonchlilikdagi zaxira halqa topologiyasi.",
            topology_data=json.dumps({"nodes": nodes_p2, "links": links_p2}),
            is_default=False
        )
        db.add(p2)

        # Preset 3: DMA Star Cluster
        nodes_p3 = [
            {"id": "RTR-DMA-GW", "name": "District Gate Industrial Router", "node_type": "router", "ip_address": "10.10.0.1", "mac_address": "52:54:00:FA:00:01", "pos_x": 500, "pos_y": 70, "status": "online"},
            {"id": "SW-DMA-NORTH", "name": "DMA North Distribution Switch", "node_type": "switch", "ip_address": "10.10.1.1", "mac_address": "52:54:00:FB:00:01", "pos_x": 300, "pos_y": 200, "status": "online"},
            {"id": "SW-DMA-SOUTH", "name": "DMA South Distribution Switch", "node_type": "switch", "ip_address": "10.10.2.1", "mac_address": "52:54:00:FB:00:02", "pos_x": 700, "pos_y": 200, "status": "online"},
            {"id": "AP-METERS-01", "name": "Smart Water Meters AP (North)", "node_type": "access_point", "ip_address": "10.10.1.50", "mac_address": "52:54:00:FC:00:01", "pos_x": 160, "pos_y": 340, "status": "online"},
            {"id": "PC-OP-01", "name": "District Operator Workstation", "node_type": "pc", "ip_address": "10.10.1.100", "mac_address": "52:54:00:FD:00:01", "pos_x": 360, "pos_y": 340, "status": "online"},
            {"id": "SRV-TELEMETRY", "name": "District Edge Telemetry Server", "node_type": "server", "ip_address": "10.10.2.10", "mac_address": "52:54:00:FE:00:01", "pos_x": 640, "pos_y": 340, "status": "online"},
            {"id": "AP-METERS-02", "name": "Smart Water Meters AP (South)", "node_type": "access_point", "ip_address": "10.10.2.50", "mac_address": "52:54:00:FC:00:02", "pos_x": 840, "pos_y": 340, "status": "online"}
        ]
        links_p3 = [
            {"id": "STAR-L01", "source_node_id": "RTR-DMA-GW", "target_node_id": "SW-DMA-NORTH", "link_type": "fiber", "bandwidth_kbps": 100000.0, "latency_ms": 1.2, "status": "healthy"},
            {"id": "STAR-L02", "source_node_id": "RTR-DMA-GW", "target_node_id": "SW-DMA-SOUTH", "link_type": "fiber", "bandwidth_kbps": 100000.0, "latency_ms": 1.2, "status": "healthy"},
            {"id": "STAR-L03", "source_node_id": "SW-DMA-NORTH", "target_node_id": "AP-METERS-01", "link_type": "wireless", "bandwidth_kbps": 54000.0, "latency_ms": 8.5, "status": "healthy"},
            {"id": "STAR-L04", "source_node_id": "SW-DMA-NORTH", "target_node_id": "PC-OP-01", "link_type": "ethernet", "bandwidth_kbps": 10000.0, "latency_ms": 2.5, "status": "healthy"},
            {"id": "STAR-L05", "source_node_id": "SW-DMA-SOUTH", "target_node_id": "SRV-TELEMETRY", "link_type": "ethernet", "bandwidth_kbps": 10000.0, "latency_ms": 2.2, "status": "healthy"},
            {"id": "STAR-L06", "source_node_id": "SW-DMA-SOUTH", "target_node_id": "AP-METERS-02", "link_type": "wireless", "bandwidth_kbps": 54000.0, "latency_ms": 9.1, "status": "healthy"}
        ]
        p3 = NetworkTopologyPreset(
            id="preset-dma-star",
            name="Yulduzsimon DMA Klasteri (Star Cluster)",
            description="Tuman suv hisoblagichlari va telemetriya serverlari uchun optimallashtirilgan yulduzsimon arxitektura.",
            topology_data=json.dumps({"nodes": nodes_p3, "links": links_p3}),
            is_default=False
        )
        db.add(p3)

        db.commit()


@router.get("/topology")
def get_topology(db: Session = Depends(get_db)):
    """Returns all nodes and links of the active network topology, synced with database."""
    ensure_network_topology_schema(db)

    # Sync from DB if simulator has no nodes
    if not network_simulator.nodes:
        db_nodes = db.query(NetworkNode).all()
        db_links = db.query(NetworkLink).all()
        nodes_data = []
        for n in db_nodes:
            nodes_data.append({
                "id": n.id,
                "name": n.name,
                "name_uz": n.name_uz,
                "name_ru": n.name_ru,
                "node_type": n.node_type,
                "ip_address": n.ip_address,
                "mac_address": n.mac_address,
                "status": n.status,
                "cpu_load": n.cpu_load,
                "memory_load": n.memory_load,
                "pos_x": n.pos_x,
                "pos_y": n.pos_y,
                "device_id": n.device_id
            })
        links_data = []
        for l in db_links:
            links_data.append({
                "id": l.id,
                "source_node_id": l.source_node_id,
                "target_node_id": l.target_node_id,
                "link_type": l.link_type,
                "bandwidth_kbps": l.bandwidth_kbps,
                "latency_ms": l.latency_ms,
                "jitter_ms": l.jitter_ms,
                "packet_loss_pct": l.packet_loss_pct,
                "traffic_kbps": l.traffic_kbps,
                "status": l.status
            })
        network_simulator.load_topology(nodes_data, links_data)

    return {
        "nodes": network_simulator.get_all_nodes(),
        "links": network_simulator.get_all_links(),
        "summary": network_simulator.get_summary()
    }


@router.get("/summary", response_model=NetworkStatusSummary)
def get_network_summary():
    """Returns network operational KPIs, average ping, packet loss, and health index."""
    s = network_simulator.get_summary()
    return NetworkStatusSummary(**s)


# -------------------------------------------------------------
# Virtual Device Nodes CRUD
# -------------------------------------------------------------
@router.post("/nodes", status_code=status.HTTP_201_CREATED)
def create_network_node(
    data: NodeCreateRequest,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Creates a new virtual device node (Router, Switch, PC, Server, Access Point).
    Persists to SQLite database and syncs with live simulator.
    """
    ensure_network_topology_schema(db)
    client_ip = request.client.host if request.client else "127.0.0.1"

    type_prefixes = {
        "router": "RTR",
        "switch": "SW",
        "server": "SRV",
        "pc": "PC",
        "access_point": "AP",
        "gateway": "GW",
        "rtu": "RTU"
    }
    n_type = data.node_type.lower()
    prefix = type_prefixes.get(n_type, "NODE")

    node_id = data.id.strip().upper() if data.id else f"{prefix}-{uuid.uuid4().hex[:6].upper()}"

    if db.query(NetworkNode).filter(NetworkNode.id == node_id).first():
        raise HTTPException(status_code=400, detail=f"Bunday ID li tugun allaqachon mavjud: {node_id}")

    # Generate IP & MAC if not provided
    suffix = (abs(hash(node_id)) % 240) + 10
    mac = data.mac_address.strip() if data.mac_address else f"52:54:00:{(hash(node_id)%80)+10:02x}:{suffix:02x}:01"
    ip = data.ip_address.strip() if data.ip_address else f"10.0.{(hash(node_id)%5)+1}.{suffix}"

    db_node = NetworkNode(
        id=node_id,
        name=data.name.strip(),
        name_uz=data.name.strip(),
        name_ru=data.name.strip(),
        node_type=n_type,
        ip_address=ip,
        mac_address=mac,
        status=data.status or "online",
        cpu_load=round(float(10.0 + (hash(node_id) % 25)), 1),
        memory_load=round(float(20.0 + (hash(node_id) % 30)), 1),
        pos_x=float(data.pos_x),
        pos_y=float(data.pos_y),
        device_id=data.device_id
    )
    db.add(db_node)
    db.commit()
    db.refresh(db_node)

    node_dict = {
        "id": db_node.id,
        "name": db_node.name,
        "name_uz": db_node.name_uz,
        "name_ru": db_node.name_ru,
        "node_type": db_node.node_type,
        "ip_address": db_node.ip_address,
        "mac_address": db_node.mac_address,
        "status": db_node.status,
        "cpu_load": db_node.cpu_load,
        "memory_load": db_node.memory_load,
        "pos_x": db_node.pos_x,
        "pos_y": db_node.pos_y,
        "device_id": db_node.device_id
    }
    network_simulator.add_node(node_dict)

    record_audit_log(
        db=db,
        action="NETWORK_NODE_CREATED",
        operator=current_user.username,
        status="success",
        details=f"Created virtual network topology node {node_id} ({data.name}, {n_type}, IP: {ip})",
        entity_type="network_node",
        entity_id=node_id,
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {
        "success": True,
        "node": node_dict,
        "summary": network_simulator.get_summary()
    }


@router.put("/nodes/{node_id}")
def update_network_node(
    node_id: str,
    data: NodeUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """Updates virtual network node name, IP address, position, or status."""
    db_node = db.query(NetworkNode).filter(NetworkNode.id == node_id).first()
    if not db_node:
        raise HTTPException(status_code=404, detail=f"Tugun topilmadi: {node_id}")

    updates = {}
    if data.name is not None:
        db_node.name = data.name.strip()
        updates["name"] = db_node.name
    if data.ip_address is not None:
        db_node.ip_address = data.ip_address.strip()
        updates["ip_address"] = db_node.ip_address
    if data.mac_address is not None:
        db_node.mac_address = data.mac_address.strip()
        updates["mac_address"] = db_node.mac_address
    if data.node_type is not None:
        db_node.node_type = data.node_type.lower()
        updates["node_type"] = db_node.node_type
    if data.status is not None:
        db_node.status = data.status
        updates["status"] = db_node.status
    if data.pos_x is not None:
        db_node.pos_x = float(data.pos_x)
        updates["pos_x"] = db_node.pos_x
    if data.pos_y is not None:
        db_node.pos_y = float(data.pos_y)
        updates["pos_y"] = db_node.pos_y

    db_node.updated_at = datetime.now(timezone.utc)
    db.commit()

    network_simulator.update_node(node_id, updates)

    return {
        "success": True,
        "node": network_simulator.nodes.get(node_id),
        "summary": network_simulator.get_summary()
    }


@router.delete("/nodes/{node_id}")
def delete_network_node(
    node_id: str,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """Deletes a virtual device node and its connected links from the topology."""
    db_node = db.query(NetworkNode).filter(NetworkNode.id == node_id).first()
    if not db_node:
        raise HTTPException(status_code=404, detail=f"Tugun topilmadi: {node_id}")

    # Delete attached links
    db.query(NetworkLink).filter(
        (NetworkLink.source_node_id == node_id) | (NetworkLink.target_node_id == node_id)
    ).delete()
    db.delete(db_node)
    db.commit()

    network_simulator.remove_node(node_id)

    client_ip = request.client.host if request.client else "127.0.0.1"
    record_audit_log(
        db=db,
        action="NETWORK_NODE_DELETED",
        operator=current_user.username,
        status="success",
        details=f"Deleted virtual network node {node_id} and its associated links",
        entity_type="network_node",
        entity_id=node_id,
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {
        "success": True,
        "message": f"Tugun {node_id} muvaffaqiyatli o'chirildi.",
        "summary": network_simulator.get_summary()
    }


# -------------------------------------------------------------
# Virtual Links & Interconnects CRUD
# -------------------------------------------------------------
@router.post("/links", status_code=status.HTTP_201_CREATED)
def create_network_link(
    data: LinkCreateRequest,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Creates a new virtual connection link between two devices.
    """
    ensure_network_topology_schema(db)
    client_ip = request.client.host if request.client else "127.0.0.1"

    # Verify nodes exist
    s_node = db.query(NetworkNode).filter(NetworkNode.id == data.source_node_id).first()
    t_node = db.query(NetworkNode).filter(NetworkNode.id == data.target_node_id).first()

    if not s_node or not t_node:
        raise HTTPException(status_code=400, detail="Ulanish uchun manba yoki nishon tugun topilmadi.")

    if data.source_node_id == data.target_node_id:
        raise HTTPException(status_code=400, detail="Qurilmani o'z-o'ziga ulash mumkin emas.")

    link_id = data.id.strip().upper() if data.id else f"LINK-{uuid.uuid4().hex[:6].upper()}"

    # Default latencies based on link type
    base_latency = 1.2 if data.link_type == "fiber" else (5.0 if data.link_type == "ethernet" else 40.0)
    latency = data.latency_ms if data.latency_ms > 0 else base_latency

    db_link = NetworkLink(
        id=link_id,
        source_node_id=data.source_node_id,
        target_node_id=data.target_node_id,
        link_type=data.link_type,
        bandwidth_kbps=data.bandwidth_kbps,
        latency_ms=latency,
        jitter_ms=1.0 if data.link_type != "wireless" else 8.0,
        packet_loss_pct=data.packet_loss_pct,
        traffic_kbps=100.0,
        status=data.status or "healthy"
    )
    db.add(db_link)
    db.commit()
    db.refresh(db_link)

    link_dict = {
        "id": db_link.id,
        "source_node_id": db_link.source_node_id,
        "target_node_id": db_link.target_node_id,
        "link_type": db_link.link_type,
        "bandwidth_kbps": db_link.bandwidth_kbps,
        "latency_ms": db_link.latency_ms,
        "jitter_ms": db_link.jitter_ms,
        "packet_loss_pct": db_link.packet_loss_pct,
        "traffic_kbps": db_link.traffic_kbps,
        "status": db_link.status
    }
    network_simulator.add_link(link_dict)

    record_audit_log(
        db=db,
        action="NETWORK_LINK_CREATED",
        operator=current_user.username,
        status="success",
        details=f"Created virtual link {link_id} ({data.source_node_id} <-> {data.target_node_id}, Type: {data.link_type})",
        entity_type="network_link",
        entity_id=link_id,
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {
        "success": True,
        "link": link_dict,
        "summary": network_simulator.get_summary()
    }


@router.put("/links/{link_id}")
def update_network_link(
    link_id: str,
    data: LinkUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """Updates virtual link properties (status, link_type, bandwidth, latency, loss)."""
    db_link = db.query(NetworkLink).filter(NetworkLink.id == link_id).first()
    if not db_link:
        raise HTTPException(status_code=404, detail=f"Aloqa liniyasi topilmadi: {link_id}")

    updates = {}
    if data.link_type is not None:
        db_link.link_type = data.link_type
        updates["link_type"] = data.link_type
    if data.bandwidth_kbps is not None:
        db_link.bandwidth_kbps = float(data.bandwidth_kbps)
        updates["bandwidth_kbps"] = db_link.bandwidth_kbps
    if data.latency_ms is not None:
        db_link.latency_ms = float(data.latency_ms)
        updates["latency_ms"] = db_link.latency_ms
    if data.packet_loss_pct is not None:
        db_link.packet_loss_pct = float(data.packet_loss_pct)
        updates["packet_loss_pct"] = db_link.packet_loss_pct
    if data.status is not None:
        db_link.status = data.status
        updates["status"] = data.status

    db_link.updated_at = datetime.now(timezone.utc)
    db.commit()

    network_simulator.update_link(link_id, updates)

    return {
        "success": True,
        "link": network_simulator.links.get(link_id),
        "summary": network_simulator.get_summary()
    }


@router.delete("/links/{link_id}")
def delete_network_link(
    link_id: str,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """Deletes a connection link from the topology."""
    db_link = db.query(NetworkLink).filter(NetworkLink.id == link_id).first()
    if not db_link:
        raise HTTPException(status_code=404, detail=f"Aloqa liniyasi topilmadi: {link_id}")

    db.delete(db_link)
    db.commit()

    network_simulator.remove_link(link_id)

    client_ip = request.client.host if request.client else "127.0.0.1"
    record_audit_log(
        db=db,
        action="NETWORK_LINK_DELETED",
        operator=current_user.username,
        status="success",
        details=f"Deleted virtual network link {link_id}",
        entity_type="network_link",
        entity_id=link_id,
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {
        "success": True,
        "message": f"Aloqa liniyasi {link_id} o'chirildi.",
        "summary": network_simulator.get_summary()
    }


# -------------------------------------------------------------
# Batch Layout & Positions Persistence
# -------------------------------------------------------------
@router.post("/topology/layout")
def update_topology_layout(
    data: LayoutBatchUpdateRequest,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """Batch updates coordinates of dragged nodes in the database and live simulator."""
    for item in data.positions:
        db_node = db.query(NetworkNode).filter(NetworkNode.id == item.id).first()
        if db_node:
            db_node.pos_x = float(item.pos_x)
            db_node.pos_y = float(item.pos_y)
        if item.id in network_simulator.nodes:
            network_simulator.nodes[item.id]["pos_x"] = float(item.pos_x)
            network_simulator.nodes[item.id]["pos_y"] = float(item.pos_y)

    db.commit()
    return {"success": True, "updated_count": len(data.positions)}


# -------------------------------------------------------------
# Topologies & Presets Persistence (Save / Load)
# -------------------------------------------------------------
@router.get("/presets")
def list_topology_presets(db: Session = Depends(get_db)):
    """Returns all saved network topology presets."""
    ensure_network_topology_schema(db)
    presets = db.query(NetworkTopologyPreset).order_by(desc(NetworkTopologyPreset.created_at)).all()
    results = []
    for p in presets:
        results.append({
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "is_default": p.is_default,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None
        })
    return {"presets": results, "count": len(results)}


@router.post("/presets", status_code=status.HTTP_201_CREATED)
def save_topology_preset(
    data: PresetCreateRequest,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """Saves the current or provided network topology as a reusable preset."""
    ensure_network_topology_schema(db)
    client_ip = request.client.host if request.client else "127.0.0.1"

    # If topology_data is not passed, snapshot current live simulator topology
    if not data.topology_data:
        top_data = {
            "nodes": network_simulator.get_all_nodes(),
            "links": network_simulator.get_all_links()
        }
    else:
        top_data = data.topology_data

    preset_id = f"preset-{uuid.uuid4().hex[:8]}"
    preset = NetworkTopologyPreset(
        id=preset_id,
        name=data.name.strip(),
        description=data.description.strip() if data.description else "Foydalanuvchi tomonidan saqlangan laboratoriya topologiyasi",
        topology_data=json.dumps(top_data),
        is_default=False
    )
    db.add(preset)
    db.commit()
    db.refresh(preset)

    record_audit_log(
        db=db,
        action="NETWORK_TOPOLOGY_SAVED",
        operator=current_user.username,
        status="success",
        details=f"Saved network topology preset '{preset.name}' ({len(top_data.get('nodes', []))} nodes)",
        entity_type="topology_preset",
        entity_id=preset_id,
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {
        "success": True,
        "message": f"Topologiya '{preset.name}' muvaffaqiyatli saqlandi.",
        "preset": {
            "id": preset.id,
            "name": preset.name,
            "description": preset.description
        }
    }


@router.post("/presets/{preset_id}/load")
def load_topology_preset(
    preset_id: str,
    request: Request,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Loads a saved topology preset into the active database tables and live simulator.
    """
    ensure_network_topology_schema(db)
    client_ip = request.client.host if request.client else "127.0.0.1"

    preset = db.query(NetworkTopologyPreset).filter(NetworkTopologyPreset.id == preset_id).first()
    if not preset:
        raise HTTPException(status_code=404, detail=f"Topologiya preseti topilmadi: {preset_id}")

    try:
        data = json.loads(preset.topology_data)
        nodes_list = data.get("nodes", [])
        links_list = data.get("links", [])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Topologiya ma'lumotlarini o'qishda xatolik: {e}")

    # Wipe current active tables
    db.query(NetworkLink).delete()
    db.query(NetworkNode).delete()
    db.commit()

    # Insert preset nodes
    for n in nodes_list:
        db_node = NetworkNode(
            id=n["id"],
            name=n.get("name", n["id"]),
            name_uz=n.get("name_uz"),
            name_ru=n.get("name_ru"),
            node_type=n.get("node_type", "router"),
            ip_address=n.get("ip_address", "10.0.0.1"),
            mac_address=n.get("mac_address", "52:54:00:10:00:01"),
            status=n.get("status", "online"),
            cpu_load=float(n.get("cpu_load", 15.0)),
            memory_load=float(n.get("memory_load", 25.0)),
            pos_x=float(n.get("pos_x", 100.0)),
            pos_y=float(n.get("pos_y", 100.0)),
            device_id=n.get("device_id")
        )
        db.add(db_node)
    db.commit()

    # Insert preset links
    for l in links_list:
        db_link = NetworkLink(
            id=l["id"],
            source_node_id=l["source_node_id"],
            target_node_id=l["target_node_id"],
            link_type=l.get("link_type", "ethernet"),
            bandwidth_kbps=float(l.get("bandwidth_kbps", 10000.0)),
            latency_ms=float(l.get("latency_ms", 5.0)),
            jitter_ms=float(l.get("jitter_ms", 1.0)),
            packet_loss_pct=float(l.get("packet_loss_pct", 0.0)),
            traffic_kbps=float(l.get("traffic_kbps", 100.0)),
            status=l.get("status", "healthy")
        )
        db.add(db_link)
    db.commit()

    # Update simulator
    network_simulator.load_topology(nodes_list, links_list)

    record_audit_log(
        db=db,
        action="NETWORK_TOPOLOGY_LOADED",
        operator=current_user.username,
        status="success",
        details=f"Loaded topology preset '{preset.name}' ({len(nodes_list)} nodes, {len(links_list)} links)",
        entity_type="topology_preset",
        entity_id=preset_id,
        ip_address=client_ip,
        user_id=current_user.id
    )

    return {
        "success": True,
        "message": f"'{preset.name}' topologiyasi faollashtirildi.",
        "nodes": network_simulator.get_all_nodes(),
        "links": network_simulator.get_all_links(),
        "summary": network_simulator.get_summary()
    }


# -------------------------------------------------------------
# Link Status Control & Global Repair
# -------------------------------------------------------------
@router.post("/links/{link_id}/status")
def update_link_status(
    link_id: str,
    status: str = Body(..., embed=True),
    latency_ms: float = Body(None, embed=True),
    packet_loss_pct: float = Body(None, embed=True),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """Controls virtual network link conditions (simulate fiber cut, high latency, radio jamming)."""
    try:
        network_simulator.set_link_status(link_id, status, latency_ms, packet_loss_pct)

        db_link = db.query(NetworkLink).filter(NetworkLink.id == link_id).first()
        if db_link:
            db_link.status = status
            if latency_ms is not None:
                db_link.latency_ms = float(latency_ms)
            if packet_loss_pct is not None:
                db_link.packet_loss_pct = float(packet_loss_pct)
            db.commit()

        db.add(AuditLog(
            user_id=current_user.id,
            action=f"NETWORK_LINK_{status.upper()}",
            operator=current_user.username,
            details=f"Link {link_id} status updated to {status} (Latency: {latency_ms}ms, Loss: {packet_loss_pct}%)",
            entity_type="network_link",
            entity_id=link_id
        ))
        db.commit()
        return {
            "success": True,
            "link": network_simulator.links[link_id],
            "summary": network_simulator.get_summary()
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/repair")
def repair_all_links(
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """Restores all network links to 100% healthy operational condition."""
    for link_id in network_simulator.links:
        network_simulator.set_link_status(link_id, "healthy")

    # Update in DB
    links = db.query(NetworkLink).all()
    for l in links:
        l.status = "healthy"
        l.packet_loss_pct = 0.0
    db.commit()

    db.add(AuditLog(
        user_id=current_user.id,
        action="NETWORK_REPAIR_ALL",
        operator=current_user.username,
        details="All operational communication links restored to healthy state",
        entity_type="network"
    ))
    db.commit()

    return {
        "success": True,
        "message_uz": "Barcha aloqa liniyalari tiklandi.",
        "message_ru": "Все каналы связи восстановлены.",
        "summary": network_simulator.get_summary()
    }


# ============================================================================
# Software-Only Network Simulation Engine Endpoints (Ping, Trace, Restart, Ports, Events)
# ============================================================================

@router.post("/simulation/ping", response_model=PingSimulationResponse)
def simulate_ping(
    req: PingSimulationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Executes a software-only ICMP Echo packet transmission simulation.
    Applies configurable routing, hop latency, packet loss, and jitter.
    Clearly marked as IS_SIMULATED=TRUE.
    """
    try:
        res = network_simulator.simulate_ping(
            source_id_or_ip=req.source_node_id or req.source_ip,
            target_id_or_ip=req.target_node_id or req.target_ip,
            packet_count=req.packet_count,
            packet_size_bytes=req.packet_size_bytes,
            timeout_ms=req.timeout_ms
        )
        return res
    except Exception as e:
        logger.error(f"Ping simulation error: {e}")
        raise HTTPException(status_code=400, detail=f"Ping simulation failed: {str(e)}")


@router.post("/simulation/traceroute", response_model=TracerouteResponse)
def simulate_traceroute(
    req: TracerouteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Simulates a hop-by-hop packet trace showing intermediate routers and switches.
    Clearly marked as IS_SIMULATED=TRUE.
    """
    try:
        res = network_simulator.simulate_traceroute(
            source_id_or_ip=req.source_node_id,
            target_id_or_ip=req.target_node_id or req.target_ip,
            max_hops=req.max_hops
        )
        return res
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Traceroute simulation failed: {str(e)}")


@router.post("/simulation/restart-device", response_model=DeviceRestartResponse)
def restart_device_simulation(
    req: DeviceRestartRequest,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Simulates a device warm restart with temporary blackout and automatic recovery.
    """
    ensure_network_topology_schema(db)
    try:
        res = network_simulator.restart_device(req.node_id, duration_seconds=req.duration_seconds)
        db_node = db.query(NetworkNode).filter(NetworkNode.id == req.node_id).first()
        if db_node:
            db_node.status = "rebooting"
            db.commit()

        db.add(AuditLog(
            user_id=current_user.id,
            action="SIMULATION_DEVICE_RESTART",
            operator=current_user.username,
            details=f"Triggered simulated reboot on {req.node_id} ({req.duration_seconds}s blackout)",
            entity_type="network_node",
            entity_id=req.node_id
        ))
        db.commit()
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/simulation/ports/{node_id}", response_model=PortStatusResponse)
def get_node_ports(
    node_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Returns virtual interface ports, operational states, and packet counters for a device.
    """
    if node_id not in network_simulator.nodes:
        db_node = db.query(NetworkNode).filter(NetworkNode.id == node_id).first()
        if not db_node:
            raise HTTPException(status_code=404, detail=f"Node '{node_id}' not found.")
        network_simulator.add_node({
            "id": db_node.id,
            "name": db_node.name,
            "node_type": db_node.node_type,
            "ip_address": db_node.ip_address,
            "status": db_node.status
        })

    ports = network_simulator.get_node_ports(node_id)
    node_name = network_simulator.nodes[node_id].get("name", node_id)
    return {
        "node_id": node_id,
        "node_name": node_name,
        "ports": ports,
        "is_simulated": True
    }


@router.post("/simulation/ports/{node_id}/{port_id}/toggle")
def toggle_port_state(
    node_id: str,
    port_id: str,
    req: Optional[PortToggleRequest] = None,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Toggles or sets the administrative state (UP/DOWN) of a virtual device port.
    """
    try:
        target_state = req.admin_state if req else None
        port = network_simulator.toggle_port(node_id, port_id, admin_state=target_state)
        db.add(AuditLog(
            user_id=current_user.id,
            action="SIMULATION_PORT_TOGGLE",
            operator=current_user.username,
            details=f"Port {port_id} on {node_id} set to {port['admin_state'].upper()}",
            entity_type="network_port",
            entity_id=f"{node_id}:{port_id}"
        ))
        db.commit()
        return {
            "success": True,
            "node_id": node_id,
            "port_id": port_id,
            "admin_state": port["admin_state"],
            "oper_state": port["oper_state"],
            "summary": network_simulator.get_summary()
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/simulation/nodes/{node_id}/ip-config")
def update_node_ip_config(
    node_id: str,
    req: IPConfigRequest,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Configures IP address, subnet mask, and default gateway for a virtual node.
    """
    ensure_network_topology_schema(db)
    try:
        updated_node = network_simulator.set_node_ip_config(
            node_id=node_id,
            ip_address=req.ip_address,
            subnet_mask=req.subnet_mask,
            gateway_ip=req.gateway_ip
        )
        db_node = db.query(NetworkNode).filter(NetworkNode.id == node_id).first()
        if db_node:
            if req.ip_address:
                db_node.ip_address = req.ip_address.strip()
            if req.subnet_mask:
                db_node.subnet_mask = req.subnet_mask.strip()
            if req.gateway_ip:
                db_node.gateway_ip = req.gateway_ip.strip()
            db.commit()

        db.add(AuditLog(
            user_id=current_user.id,
            action="SIMULATION_IP_CONFIG",
            operator=current_user.username,
            details=f"Updated IP configuration for {node_id}: {req.ip_address} (GW: {req.gateway_ip})",
            entity_type="network_node",
            entity_id=node_id
        ))
        db.commit()
        return {
            "success": True,
            "node": updated_node,
            "is_simulated": True
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/simulation/scenarios", response_model=List[ScenarioItem])
def list_failure_scenarios(
    current_user: User = Depends(get_current_user)
):
    """
    Returns the catalog of available connection failure and fault injection scenarios.
    """
    return network_simulator.get_failure_scenarios()


@router.post("/simulation/scenarios/{scenario_id}/execute", response_model=ScenarioExecuteResponse)
def execute_failure_scenario(
    scenario_id: str,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Triggers an instant network connection failure scenario.
    """
    ensure_network_topology_schema(db)
    try:
        res = network_simulator.execute_scenario(scenario_id)

        for lid in res["affected_links"]:
            if lid in network_simulator.links:
                sim_link = network_simulator.links[lid]
                db_link = db.query(NetworkLink).filter(NetworkLink.id == lid).first()
                if db_link:
                    db_link.status = sim_link["status"]
                    db_link.latency_ms = sim_link["latency_ms"]
                    db_link.packet_loss_pct = sim_link["packet_loss_pct"]

        for nid in res["affected_nodes"]:
            if nid in network_simulator.nodes:
                sim_node = network_simulator.nodes[nid]
                db_node = db.query(NetworkNode).filter(NetworkNode.id == nid).first()
                if db_node:
                    db_node.status = sim_node["status"]

        db.commit()

        db.add(AuditLog(
            user_id=current_user.id,
            action="SIMULATION_SCENARIO_EXECUTE",
            operator=current_user.username,
            details=f"Executed fault scenario '{scenario_id}': {res['summary']}",
            entity_type="simulation",
            entity_id=scenario_id
        ))
        db.commit()
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/simulation/heal")
def heal_network_simulation(
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"])),
    db: Session = Depends(get_db)
):
    """
    Emergency auto-mitigation restoring all virtual links, ports, and nodes to healthy state.
    """
    ensure_network_topology_schema(db)
    network_simulator.heal_all()

    links = db.query(NetworkLink).all()
    for l in links:
        l.status = "healthy"
        l.packet_loss_pct = 0.0
    nodes = db.query(NetworkNode).all()
    for n in nodes:
        n.status = "online"
    db.commit()

    db.add(AuditLog(
        user_id=current_user.id,
        action="SIMULATION_HEAL_ALL",
        operator=current_user.username,
        details="Restored all simulation links, ports, and nodes to healthy condition",
        entity_type="simulation"
    ))
    db.commit()

    return {
        "success": True,
        "message_uz": "Tarmoq to'liq tiklandi va sog'lomlashtirildi.",
        "message_ru": "Сеть полностью восстановлена.",
        "summary": network_simulator.get_summary(),
        "is_simulated": True
    }


@router.get("/simulation/events", response_model=List[NetworkEventOut])
def list_network_events(
    severity: Optional[str] = None,
    node_id: Optional[str] = None,
    event_type: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Returns live simulation network event logs with filtering by severity, node, and type.
    """
    ensure_network_topology_schema(db)
    events = network_simulator.get_events(
        severity=severity,
        node_id=node_id,
        event_type=event_type,
        search=search,
        limit=limit
    )
    return events


# ============================================================================
# IP & Subnet Calculation, VLSM Planner, and Gateway Validation Endpoints
# ============================================================================

@router.post("/subnet/calculate", response_model=SubnetCalculateResponse)
def api_calculate_subnet(
    req: SubnetCalculateRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Performs full IPv4 and subnet mask / CIDR mathematical analysis:
    Calculates network address, broadcast address, first and last usable host IPs,
    available host count, binary octets, and RFC scopes.
    """
    try:
        res = calculate_subnet(req.ip_address, req.prefix_or_mask)
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/subnet/divide")
def api_divide_subnet(
    req: SubnetDivisionRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Divides an IPv4 base block into subnets using equal division or VLSM.
    """
    try:
        res = divide_subnet(
            base_cidr=req.base_cidr,
            num_subnets=req.num_subnets,
            host_requirements=req.host_requirements
        )
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/subnet/validate-gateway", response_model=GatewayValidationResponse)
def api_validate_gateway(
    req: GatewayValidationRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Validates that a default gateway IP belongs to the subnet and is within usable host range.
    """
    is_valid, err = validate_gateway_for_subnet(req.gateway_ip, req.subnet_cidr)
    return {
        "is_valid": is_valid,
        "gateway_ip": req.gateway_ip,
        "subnet_cidr": req.subnet_cidr,
        "error_message": err,
        "is_simulated": True
    }


# ============================================================================
# VLAN Management & Virtual Switch Port Assignment Endpoints
# ============================================================================

@router.get("/vlans", response_model=List[VlanResponse])
def list_vlans(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Returns all configured IEEE 802.1Q virtual local area networks (VLANs).
    """
    ensure_network_topology_schema(db)
    vlans = db.query(NetworkVlan).order_by(NetworkVlan.vlan_id.asc()).all()
    return vlans


@router.post("/vlans", response_model=VlanResponse, status_code=status.HTTP_201_CREATED)
def create_vlan(
    req: VlanCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Creates a new virtual LAN with subnet and default gateway validation.
    """
    ensure_network_topology_schema(db)

    # Validate subnet CIDR
    try:
        calculate_subnet(req.subnet_cidr)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid subnet CIDR: {e}")

    # Validate Gateway IP
    is_gw_valid, gw_err = validate_gateway_for_subnet(req.gateway_ip, req.subnet_cidr)
    if not is_gw_valid:
        raise HTTPException(status_code=400, detail=gw_err)

    # Check VLAN ID uniqueness
    existing = db.query(NetworkVlan).filter(NetworkVlan.vlan_id == req.vlan_id).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"VLAN ID {req.vlan_id} already exists.")

    new_vlan = NetworkVlan(
        id=f"vlan-{req.vlan_id}",
        vlan_id=req.vlan_id,
        name=req.name.strip(),
        description=req.description,
        subnet_cidr=req.subnet_cidr.strip(),
        gateway_ip=req.gateway_ip.strip(),
        dhcp_enabled=req.dhcp_enabled,
        is_active=True
    )
    db.add(new_vlan)
    db.commit()
    db.refresh(new_vlan)

    network_simulator.log_event(
        severity="info",
        event_type="vlan_created",
        message=f"VLAN {new_vlan.vlan_id} ('{new_vlan.name}') created on subnet {new_vlan.subnet_cidr}.",
        message_uz=f"VLAN {new_vlan.vlan_id} ('{new_vlan.name}') {new_vlan.subnet_cidr} tarmog'ida yaratildi.",
        message_ru=f"VLAN {new_vlan.vlan_id} ('{new_vlan.name}') успешно создан в подсети {new_vlan.subnet_cidr}."
    )

    db.add(AuditLog(
        user_id=current_user.id,
        action="VLAN_CREATE",
        operator=current_user.username,
        details=f"Created VLAN {req.vlan_id} ({req.name}) on {req.subnet_cidr}",
        entity_type="vlan",
        entity_id=str(req.vlan_id)
    ))
    db.commit()

    return new_vlan


@router.put("/vlans/{vlan_id}", response_model=VlanResponse)
def update_vlan(
    vlan_id: int,
    req: VlanUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Updates an existing VLAN's name, description, or gateway.
    """
    ensure_network_topology_schema(db)
    vlan = db.query(NetworkVlan).filter(NetworkVlan.vlan_id == vlan_id).first()
    if not vlan:
        raise HTTPException(status_code=404, detail=f"VLAN {vlan_id} not found.")

    if req.name is not None:
        vlan.name = req.name.strip()
    if req.description is not None:
        vlan.description = req.description.strip()
    if req.subnet_cidr is not None:
        try:
            calculate_subnet(req.subnet_cidr)
            vlan.subnet_cidr = req.subnet_cidr.strip()
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid subnet CIDR: {e}")
    if req.gateway_ip is not None:
        is_gw_valid, gw_err = validate_gateway_for_subnet(req.gateway_ip, vlan.subnet_cidr)
        if not is_gw_valid:
            raise HTTPException(status_code=400, detail=gw_err)
        vlan.gateway_ip = req.gateway_ip.strip()
    if req.dhcp_enabled is not None:
        vlan.dhcp_enabled = req.dhcp_enabled
    if req.is_active is not None:
        vlan.is_active = req.is_active

    db.commit()
    db.refresh(vlan)
    return vlan


@router.delete("/vlans/{vlan_id}")
def delete_vlan(
    vlan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin"]))
):
    """
    Deletes a VLAN (cannot delete default Management VLAN 1).
    """
    ensure_network_topology_schema(db)
    if vlan_id == 1:
        raise HTTPException(status_code=400, detail="Default Management VLAN 1 cannot be deleted.")

    vlan = db.query(NetworkVlan).filter(NetworkVlan.vlan_id == vlan_id).first()
    if not vlan:
        raise HTTPException(status_code=404, detail=f"VLAN {vlan_id} not found.")

    db.delete(vlan)
    db.commit()

    network_simulator.log_event(
        severity="warning",
        event_type="vlan_deleted",
        message=f"VLAN {vlan_id} ('{vlan.name}') deleted from network database.",
        message_uz=f"VLAN {vlan_id} bazadan o'chirildi.",
        message_ru=f"VLAN {vlan_id} удален из базы данных сети."
    )

    db.add(AuditLog(
        user_id=current_user.id,
        action="VLAN_DELETE",
        operator=current_user.username,
        details=f"Deleted VLAN {vlan_id} ({vlan.name})",
        entity_type="vlan",
        entity_id=str(vlan_id)
    ))
    db.commit()

    return {"success": True, "message": f"VLAN {vlan_id} deleted."}


@router.post("/vlans/assign-port", response_model=PortVlanAssignResponse)
def assign_port_vlan(
    req: PortVlanAssignRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Assigns a virtual switch or device port to a VLAN (Access or Trunk mode).
    """
    ensure_network_topology_schema(db)

    vlan = db.query(NetworkVlan).filter(NetworkVlan.vlan_id == req.vlan_id).first()
    if not vlan:
        raise HTTPException(status_code=404, detail=f"VLAN {req.vlan_id} not found.")

    if req.node_id not in network_simulator.nodes:
        raise HTTPException(status_code=404, detail=f"Device '{req.node_id}' not found.")

    ports = network_simulator.node_ports.get(req.node_id, {})
    if req.port_id not in ports:
        network_simulator._init_node_ports(req.node_id)
        ports = network_simulator.node_ports.get(req.node_id, {})
        if req.port_id not in ports:
            raise HTTPException(status_code=404, detail=f"Port '{req.port_id}' not found on '{req.node_id}'.")

    port = ports[req.port_id]
    port["vlan_id"] = req.vlan_id
    port["port_mode"] = req.port_mode
    port["allowed_vlans"] = req.allowed_vlans or [req.vlan_id]

    network_simulator.log_event(
        severity="info",
        event_type="vlan_assigned",
        source_node_id=req.node_id,
        message=f"Port {req.port_id} on {req.node_id} assigned to VLAN {req.vlan_id} ({req.port_mode.upper()} mode).",
        message_uz=f"{req.node_id} dagi {req.port_id} porti VLAN {req.vlan_id} ga biriktirildi ({req.port_mode.upper()}).",
        message_ru=f"Порт {req.port_id} на {req.node_id} назначен в VLAN {req.vlan_id} (режим {req.port_mode.upper()})."
    )

    db.add(AuditLog(
        user_id=current_user.id,
        action="VLAN_PORT_ASSIGN",
        operator=current_user.username,
        details=f"Assigned {req.node_id}:{req.port_id} to VLAN {req.vlan_id} ({req.port_mode})",
        entity_type="vlan",
        entity_id=f"{req.node_id}:{req.port_id}"
    ))
    db.commit()

    return {
        "node_id": req.node_id,
        "port_id": req.port_id,
        "vlan_id": req.vlan_id,
        "port_mode": req.port_mode,
        "allowed_vlans": port["allowed_vlans"],
        "message": f"Port {req.port_id} configured in {req.port_mode.upper()} mode for VLAN {req.vlan_id}.",
        "is_simulated": True
    }


# ============================================================================
# DHCP Address Pool Simulation Endpoints
# ============================================================================

@router.get("/dhcp/pools", response_model=List[DhcpPoolResponse])
def list_dhcp_pools(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Returns all configured DHCP address pools and active lease counts.
    """
    ensure_network_topology_schema(db)
    pools = db.query(DhcpPool).all()
    results = []
    for p in pools:
        lease_count = db.query(DhcpLease).filter(
            DhcpLease.pool_id == p.id,
            DhcpLease.status == "active"
        ).count()
        results.append({
            "id": p.id,
            "name": p.name,
            "vlan_id": p.vlan_id,
            "subnet_cidr": p.subnet_cidr,
            "gateway_ip": p.gateway_ip,
            "range_start": p.range_start,
            "range_end": p.range_end,
            "dns_servers": p.dns_servers,
            "lease_time_seconds": p.lease_time_seconds,
            "active_leases_count": lease_count,
            "is_simulated": True
        })
    return results


@router.post("/dhcp/pools", response_model=DhcpPoolResponse, status_code=status.HTTP_201_CREATED)
def create_dhcp_pool(
    req: DhcpPoolCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator"]))
):
    """
    Creates a new DHCP IP address pool with address range and boundary verification.
    """
    ensure_network_topology_schema(db)

    try:
        sub = calculate_subnet(req.subnet_cidr)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid subnet CIDR: {e}")

    is_gw_valid, gw_err = validate_gateway_for_subnet(req.gateway_ip, req.subnet_cidr)
    if not is_gw_valid:
        raise HTTPException(status_code=400, detail=gw_err)

    v_start, err_start = validate_ipv4(req.range_start)
    if not v_start:
        raise HTTPException(status_code=400, detail=f"Invalid range_start: {err_start}")

    v_end, err_end = validate_ipv4(req.range_end)
    if not v_end:
        raise HTTPException(status_code=400, detail=f"Invalid range_end: {err_end}")

    s_int = ip_to_int(req.range_start)
    e_int = ip_to_int(req.range_end)
    if s_int > e_int:
        raise HTTPException(status_code=400, detail=f"range_start ({req.range_start}) cannot be greater than range_end ({req.range_end}).")

    net_int = ip_to_int(sub["network_address"])
    broad_int = ip_to_int(sub["broadcast_address"])

    if s_int <= net_int or e_int >= broad_int:
        raise HTTPException(status_code=400, detail=f"DHCP range must be within usable host range ({sub['first_usable_ip']} - {sub['last_usable_ip']}).")

    pool_id = f"pool-{uuid.uuid4().hex[:8]}"
    new_pool = DhcpPool(
        id=pool_id,
        vlan_id=req.vlan_id,
        name=req.name.strip(),
        subnet_cidr=req.subnet_cidr.strip(),
        gateway_ip=req.gateway_ip.strip(),
        range_start=req.range_start.strip(),
        range_end=req.range_end.strip(),
        dns_servers=req.dns_servers or "10.0.0.1,1.1.1.1",
        lease_time_seconds=req.lease_time_seconds or 86400
    )
    db.add(new_pool)
    db.commit()

    return {
        "id": new_pool.id,
        "name": new_pool.name,
        "vlan_id": new_pool.vlan_id,
        "subnet_cidr": new_pool.subnet_cidr,
        "gateway_ip": new_pool.gateway_ip,
        "range_start": new_pool.range_start,
        "range_end": new_pool.range_end,
        "dns_servers": new_pool.dns_servers,
        "lease_time_seconds": new_pool.lease_time_seconds,
        "active_leases_count": 0,
        "is_simulated": True
    }


@router.post("/dhcp/request-lease", response_model=DhcpLeaseResponse)
def request_dhcp_lease_simulation(
    req: DhcpLeaseRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Simulates dynamic IP lease acquisition by a virtual device from a DHCP pool.
    Updates the device's IP and gateway parameters in the simulation topology.
    """
    ensure_network_topology_schema(db)
    try:
        lease_data = VlanDhcpService.request_dhcp_lease(
            db=db,
            pool_id=req.pool_id,
            mac_address=req.mac_address,
            client_hostname=req.client_hostname,
            device_id=req.device_id
        )

        if req.device_id and req.device_id in network_simulator.nodes:
            network_simulator.set_node_ip_config(
                node_id=req.device_id,
                ip_address=lease_data["ip_address"],
                subnet_mask=lease_data["subnet_mask"],
                gateway_ip=lease_data["gateway_ip"]
            )

        network_simulator.log_event(
            severity="info",
            event_type="dhcp_lease_granted",
            message=f"DHCP Lease granted: IP {lease_data['ip_address']} assigned to MAC {req.mac_address} (GW: {lease_data['gateway_ip']}).",
            message_uz=f"DHCP ijarasi berildi: {req.mac_address} MAC manziliga {lease_data['ip_address']} IP berildi.",
            message_ru=f"Выдана аренда DHCP: IP {lease_data['ip_address']} назначен для MAC {req.mac_address}."
        )

        return lease_data
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/dhcp/release-lease/{lease_id}")
def release_dhcp_lease_simulation(
    lease_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Releases an active DHCP lease back to the pool.
    """
    ensure_network_topology_schema(db)
    success = VlanDhcpService.release_dhcp_lease(db, lease_id)
    if not success:
        raise HTTPException(status_code=404, detail="Lease not found.")
    return {"success": True, "message": f"Lease '{lease_id}' successfully released."}


@router.get("/dhcp/leases")
def list_dhcp_leases(
    pool_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Lists all DHCP lease records (active, released, expired).
    """
    ensure_network_topology_schema(db)
    query = db.query(DhcpLease)
    if pool_id:
        query = query.filter(DhcpLease.pool_id == pool_id)
    leases = query.order_by(DhcpLease.lease_start.desc()).all()
    return [
        {
            "id": l.id,
            "pool_id": l.pool_id,
            "ip_address": l.ip_address,
            "mac_address": l.mac_address,
            "client_hostname": l.client_hostname,
            "device_id": l.device_id,
            "lease_start": l.lease_start.isoformat() if l.lease_start else None,
            "lease_end": l.lease_end.isoformat() if l.lease_end else None,
            "status": l.status,
            "is_simulated": True
        }
        for l in leases
    ]

