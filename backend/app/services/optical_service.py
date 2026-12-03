import json
import uuid
import random
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple

from backend.app.database import SessionLocal
from backend.app.models.subscriber_access import OpticalOlt, OpticalPonPort, OpticalOnu
from backend.app.models.subscriber import Subscriber
from backend.app.models.building import Building, Apartment

logger = logging.getLogger("netwater.optical")


def utc_now():
    return datetime.now(timezone.utc)


# ============================================================================
# Pure Optical Physics Simulation Calculations
# ============================================================================

SPLITTER_LOSS_MAP = {
    "1:2": 3.5,
    "1:4": 7.2,
    "1:8": 10.5,
    "1:16": 13.8,
    "1:32": 17.1,
    "1:64": 20.5,
    "1:128": 24.0
}

DEFAULT_FIBER_LOSS_PER_KM = 0.35   # Single-mode G.652D fiber attenuation at 1490nm (dB/km)
DEFAULT_CONNECTOR_LOSS_DB = 1.5    # ODF, FAT, and drop splice connector loss (dB)


def calculate_optical_budget(
    tx_power_dbm: float,
    distance_km: float,
    splitter_ratio: str = "1:32",
    connector_loss_db: float = DEFAULT_CONNECTOR_LOSS_DB,
    fiber_loss_per_km: float = DEFAULT_FIBER_LOSS_PER_KM,
    added_attenuation_db: float = 0.0
) -> Dict[str, Any]:
    """
    Computes passive optical network (ODN) signal loss and received optical power at the ONU.
    Formula:
        Loss = SplitterLoss + (Distance * FiberLossPerKm) + ConnectorLoss + AddedFaultAttenuation
        RxPower = TxPower - Loss
    """
    splitter_loss = SPLITTER_LOSS_MAP.get(splitter_ratio, 17.1)
    fiber_run_loss = round(distance_km * fiber_loss_per_km, 2)
    total_loss = round(splitter_loss + fiber_run_loss + connector_loss_db + added_attenuation_db, 2)
    rx_power = round(tx_power_dbm - total_loss, 2)

    # Classify optical signal health based on ITU-T G.984 GPON standards
    if rx_power >= -24.0:
        health = "optimal"
        health_label = "Optimal Signal (-15 to -24 dBm)"
        health_color = "#10b981"  # Emerald Green
    elif rx_power >= -28.0:
        health = "marginal"
        health_label = "Marginal Signal (-24 to -28 dBm)"
        health_color = "#f59e0b"  # Amber Warning
    elif rx_power >= -32.0:
        health = "critical"
        health_label = "Critical Weak Signal (-28 to -32 dBm)"
        health_color = "#f97316"  # Orange Alert
    else:
        health = "los"
        health_label = "Loss of Signal (LOS) / Fiber Cut (< -32 dBm)"
        health_color = "#ef4444"  # Red

    return {
        "tx_power_dbm": tx_power_dbm,
        "distance_km": distance_km,
        "splitter_ratio": splitter_ratio,
        "splitter_loss_db": splitter_loss,
        "fiber_run_loss_db": fiber_run_loss,
        "connector_loss_db": connector_loss_db,
        "added_attenuation_db": added_attenuation_db,
        "total_optical_loss_db": total_loss,
        "rx_optical_power_dbm": rx_power,
        "signal_health": health,
        "signal_health_label": health_label,
        "signal_health_color": health_color,
        "is_simulated": True
    }


# ============================================================================
# Optical Access Service Manager
# ============================================================================

class OpticalAccessService:
    """
    Manages Virtual Optical Line Terminals (OLT), PON interface ports,
    and Optical Network Units (ONU/ONT) for subscriber access networks.
    """

    @staticmethod
    def ensure_default_optical_network(db):
        """Seeds canonical FTTH / GPON infrastructure if tables are empty."""
        olt_count = db.query(OpticalOlt).count()
        if olt_count > 0:
            return

        logger.info("Seeding canonical FTTH / GPON subscriber access network infrastructure...")

        # 1. Create Core and District OLTs
        olt_core = OpticalOlt(
            id="olt-dma1-core",
            name="OLT-DMA1-CORE-MA5800",
            model="Huawei SmartAX MA5800-X7",
            vendor="Huawei",
            management_ip="10.0.1.20",
            mac_address="52:54:00:20:01:01",
            location="Central SCADA Optical Distribution Hub",
            district="DMA-1 Central",
            total_pon_ports=16,
            status="online",
            uplink_bandwidth_gbps=40.0,
            is_simulated=True
        )
        olt_dist = OpticalOlt(
            id="olt-dma2-dist",
            name="OLT-DMA2-DIST-C300",
            model="ZTE ZXA10 C300",
            vendor="ZTE",
            management_ip="10.0.3.20",
            mac_address="52:54:00:30:02:01",
            location="District Pump Substation 2 Exchange",
            district="DMA-2 Industrial",
            total_pon_ports=8,
            status="online",
            uplink_bandwidth_gbps=20.0,
            is_simulated=True
        )
        db.add_all([olt_core, olt_dist])
        db.commit()

        # 2. Create PON Ports on Core OLT
        pon_ports = [
            OpticalPonPort(
                id="olt-dma1-core-pon1",
                olt_id="olt-dma1-core",
                port_number="PON 1/1",
                transceiver_class="Class C+",
                tx_optical_power_dbm=4.8,
                rx_sensitivity_dbm=-32.0,
                max_split_ratio=64,
                admin_state="up",
                oper_state="up"
            ),
            OpticalPonPort(
                id="olt-dma1-core-pon2",
                olt_id="olt-dma1-core",
                port_number="PON 1/2",
                transceiver_class="Class C+",
                tx_optical_power_dbm=4.5,
                rx_sensitivity_dbm=-32.0,
                max_split_ratio=64,
                admin_state="up",
                oper_state="up"
            ),
            OpticalPonPort(
                id="olt-dma1-core-pon3",
                olt_id="olt-dma1-core",
                port_number="PON 1/3",
                transceiver_class="Class C+",
                tx_optical_power_dbm=4.6,
                rx_sensitivity_dbm=-32.0,
                max_split_ratio=64,
                admin_state="up",
                oper_state="up"
            ),
            OpticalPonPort(
                id="olt-dma1-core-pon4",
                olt_id="olt-dma1-core",
                port_number="PON 1/4",
                transceiver_class="Class C+",
                tx_optical_power_dbm=4.5,
                rx_sensitivity_dbm=-32.0,
                max_split_ratio=64,
                admin_state="up",
                oper_state="up"
            ),
            # District OLT Ports
            OpticalPonPort(
                id="olt-dma2-dist-pon1",
                olt_id="olt-dma2-dist",
                port_number="PON 1/1",
                transceiver_class="Class B+",
                tx_optical_power_dbm=3.2,
                rx_sensitivity_dbm=-28.0,
                max_split_ratio=64,
                admin_state="up",
                oper_state="up"
            ),
            OpticalPonPort(
                id="olt-dma2-dist-pon2",
                olt_id="olt-dma2-dist",
                port_number="PON 1/2",
                transceiver_class="Class B+",
                tx_optical_power_dbm=3.0,
                rx_sensitivity_dbm=-28.0,
                max_split_ratio=64,
                admin_state="up",
                oper_state="up"
            )
        ]
        db.add_all(pon_ports)
        db.commit()

        # 3. Retrieve available Subscribers and Buildings for associations
        subscribers = db.query(Subscriber).limit(10).all()
        buildings = db.query(Building).all()
        bld_map = {b.id: b for b in buildings}

        # Canonical ONU device templates
        onu_templates = [
            {
                "id": "onu-b1-apt101",
                "serial_number": "HWTC-7F41A101",
                "loid": "loid-uzb-101",
                "name": "ONT-Navoiy-Apt101",
                "model": "EchoLife EG8145V5 GPON ONT",
                "vendor": "Huawei",
                "onu_type": "ftth_residential",
                "olt_id": "olt-dma1-core",
                "pon_port_id": "olt-dma1-core-pon1",
                "sub_idx": 0,
                "building_id": "BLD-01",
                "apartment_id": 1,
                "distance_km": 1.4,
                "splitter": "1:32",
                "status": "online",
                "added_loss": 0.0,
                "ip": "10.0.2.101",
                "mac": "52:54:00:88:01:01",
                "ssid": "NETWATER-Fiber-101",
                "clients": 4
            },
            {
                "id": "onu-b1-apt102",
                "serial_number": "HWTC-7F41A102",
                "loid": "loid-uzb-102",
                "name": "ONT-Navoiy-Apt102",
                "model": "EchoLife EG8145V5 GPON ONT",
                "vendor": "Huawei",
                "onu_type": "ftth_residential",
                "olt_id": "olt-dma1-core",
                "pon_port_id": "olt-dma1-core-pon1",
                "sub_idx": 1,
                "building_id": "BLD-01",
                "apartment_id": 2,
                "distance_km": 1.5,
                "splitter": "1:32",
                "status": "online",
                "added_loss": 0.0,
                "ip": "10.0.2.102",
                "mac": "52:54:00:88:01:02",
                "ssid": "NETWATER-Fiber-102",
                "clients": 3
            },
            {
                "id": "onu-b1-riser-water",
                "serial_number": "HWTC-SCADA-W01",
                "loid": "loid-scada-bld01",
                "name": "ONT-SmartWater-Gateway-B1",
                "model": "Huawei OptiXstar P812E Industrial ONT",
                "vendor": "Huawei",
                "onu_type": "smart_water_gateway",
                "olt_id": "olt-dma1-core",
                "pon_port_id": "olt-dma1-core-pon1",
                "sub_idx": None,
                "building_id": "BLD-01",
                "apartment_id": None,
                "distance_km": 1.3,
                "splitter": "1:32",
                "status": "online",
                "added_loss": 0.0,
                "ip": "10.0.2.20",
                "mac": "52:54:00:88:01:20",
                "ssid": "NETWATER-M-Bus-Telemetry",
                "clients": 8
            },
            {
                "id": "onu-b2-ind-main",
                "serial_number": "ZTEG-9C12B201",
                "loid": "loid-ind-b2",
                "name": "ONT-IndustrialPark-Feed",
                "model": "ZTE F670L GPON ONU",
                "vendor": "ZTE",
                "onu_type": "mdu_riser",
                "olt_id": "olt-dma1-core",
                "pon_port_id": "olt-dma1-core-pon2",
                "sub_idx": 2,
                "building_id": "BLD-02",
                "apartment_id": None,
                "distance_km": 3.8,
                "splitter": "1:16",
                "status": "online",
                "added_loss": 0.0,
                "ip": "10.0.2.110",
                "mac": "52:54:00:88:02:01",
                "ssid": "NETWATER-Industrial-OT",
                "clients": 6
            },
            {
                "id": "onu-b3-eco-701",
                "serial_number": "HWTC-8E23C301",
                "loid": "loid-uzb-301",
                "name": "ONT-Yunusobod-Eco-701",
                "model": "EchoLife EG8145V5 GPON ONT",
                "vendor": "Huawei",
                "onu_type": "ftth_residential",
                "olt_id": "olt-dma1-core",
                "pon_port_id": "olt-dma1-core-pon3",
                "sub_idx": 3,
                "building_id": "BLD-03",
                "apartment_id": None,
                "distance_km": 5.2,
                "splitter": "1:32",
                "status": "online",
                "added_loss": 0.0,
                "ip": "10.0.2.131",
                "mac": "52:54:00:88:03:01",
                "ssid": "NETWATER-EcoHome-701",
                "clients": 5
            },
            {
                "id": "onu-b3-eco-marginal",
                "serial_number": "HWTC-8E23C302",
                "loid": "loid-uzb-302",
                "name": "ONT-Yunusobod-Edge-702",
                "model": "EchoLife EG8145V5 GPON ONT",
                "vendor": "Huawei",
                "onu_type": "ftth_residential",
                "olt_id": "olt-dma1-core",
                "pon_port_id": "olt-dma1-core-pon3",
                "sub_idx": 4,
                "building_id": "BLD-03",
                "apartment_id": None,
                "distance_km": 11.5,
                "splitter": "1:64",
                "status": "online",
                "added_loss": 1.5,
                "ip": "10.0.2.132",
                "mac": "52:54:00:88:03:02",
                "ssid": "NETWATER-EcoHome-702",
                "clients": 2
            },
            {
                "id": "onu-b2-fault-bend",
                "serial_number": "ZTEG-9C12B299",
                "loid": "loid-fault-bend",
                "name": "ONT-Industrial-BendFault",
                "model": "ZTE F670L GPON ONU",
                "vendor": "ZTE",
                "onu_type": "mdu_riser",
                "olt_id": "olt-dma2-dist",
                "pon_port_id": "olt-dma2-dist-pon1",
                "sub_idx": None,
                "building_id": "BLD-02",
                "apartment_id": None,
                "distance_km": 6.8,
                "splitter": "1:32",
                "status": "online",
                "added_loss": 7.5,
                "ip": "10.0.2.140",
                "mac": "52:54:00:88:04:01",
                "ssid": "NETWATER-Facility-Fault",
                "clients": 1
            },
            {
                "id": "onu-b1-los-cut",
                "serial_number": "HWTC-7F41A999",
                "loid": "loid-fiber-cut",
                "name": "ONT-Navoiy-FiberCut-Demo",
                "model": "EchoLife EG8145V5 GPON ONT",
                "vendor": "Huawei",
                "onu_type": "ftth_residential",
                "olt_id": "olt-dma1-core",
                "pon_port_id": "olt-dma1-core-pon2",
                "sub_idx": None,
                "building_id": "BLD-01",
                "apartment_id": None,
                "distance_km": 2.2,
                "splitter": "1:32",
                "status": "fiber_cut",
                "added_loss": 30.0,
                "ip": "10.0.2.199",
                "mac": "52:54:00:88:09:99",
                "ssid": "NETWATER-Offline-ONT",
                "clients": 0
            }
        ]

        port_map = {p.id: p for p in pon_ports}
        onus = []

        for tmpl in onu_templates:
            port = port_map.get(tmpl["pon_port_id"])
            tx_pow = port.tx_optical_power_dbm if port else 4.5
            budget = calculate_optical_budget(
                tx_power_dbm=tx_pow,
                distance_km=tmpl["distance_km"],
                splitter_ratio=tmpl["splitter"],
                added_attenuation_db=tmpl["added_loss"]
            )

            sub_id = None
            if tmpl["sub_idx"] is not None and tmpl["sub_idx"] < len(subscribers):
                sub_id = subscribers[tmpl["sub_idx"]].id

            eth_ports = [
                {
                    "port": "GE1",
                    "status": "up" if tmpl["status"] == "online" else "down",
                    "speed_mbps": 1000,
                    "vlan_id": 20 if tmpl["onu_type"] == "smart_water_gateway" else 40,
                    "connected_device": "M-Bus Smart Water Concentrator" if tmpl["onu_type"] == "smart_water_gateway" else "Resident PC / Workstation"
                },
                {
                    "port": "GE2",
                    "status": "up" if tmpl["status"] == "online" else "down",
                    "speed_mbps": 1000,
                    "vlan_id": 40,
                    "connected_device": "Smart TV / Streaming Box"
                },
                {
                    "port": "GE3",
                    "status": "down",
                    "speed_mbps": 100,
                    "vlan_id": 10,
                    "connected_device": "Unconnected"
                },
                {
                    "port": "GE4",
                    "status": "down",
                    "speed_mbps": 100,
                    "vlan_id": 1,
                    "connected_device": "Unconnected"
                }
            ]

            wifi_conf = {
                "enabled": tmpl["status"] == "online",
                "ssid": tmpl["ssid"],
                "standards": "802.11ax (Wi-Fi 6) & 802.11ac",
                "bands": "2.4 GHz / 5.0 GHz Dual-Band Concurrent",
                "channel_2g": 6,
                "channel_5g": 36,
                "channel_width": "80 MHz",
                "security": "WPA3-Personal / WPA2-PSK",
                "tx_power_percent": 100,
                "connected_clients_count": tmpl["clients"] if tmpl["status"] == "online" else 0
            }

            onu = OpticalOnu(
                id=tmpl["id"],
                serial_number=tmpl["serial_number"],
                loid=tmpl["loid"],
                name=tmpl["name"],
                model=tmpl["model"],
                vendor=tmpl["vendor"],
                onu_type=tmpl["onu_type"],
                olt_id=tmpl["olt_id"],
                pon_port_id=tmpl["pon_port_id"],
                subscriber_id=sub_id,
                building_id=tmpl["building_id"] if tmpl["building_id"] in bld_map else None,
                apartment_id=tmpl["apartment_id"],
                fiber_distance_km=tmpl["distance_km"],
                splitter_ratio=tmpl["splitter"],
                rx_optical_power_dbm=budget["rx_optical_power_dbm"] if tmpl["status"] != "fiber_cut" else -45.0,
                tx_optical_power_dbm=2.2,
                optical_loss_db=budget["total_optical_loss_db"],
                added_attenuation_db=tmpl["added_loss"],
                status=tmpl["status"],
                ip_address=tmpl["ip"],
                mac_address=tmpl["mac"],
                ethernet_ports_json=json.dumps(eth_ports),
                wifi_config_json=json.dumps(wifi_conf),
                is_simulated=True
            )
            onus.append(onu)

        db.add_all(onus)
        db.commit()
        logger.info(f"Seeded {len(onus)} canonical ONUs across 6 PON ports.")

    # ------------------------------------------------------------------------
    # OLT Management
    # ------------------------------------------------------------------------

    @staticmethod
    def create_olt(
        db,
        name: str,
        management_ip: str,
        mac_address: str,
        model: str = "Huawei SmartAX MA5800-X7",
        vendor: str = "Huawei",
        location: str = "Central SCADA Optical Distribution Hub",
        district: str = "DMA-1 Central",
        total_pon_ports: int = 16,
        uplink_bandwidth_gbps: float = 40.0,
        default_ports_count: int = 4
    ) -> OpticalOlt:
        """Creates a new virtual Optical Line Terminal (OLT) and initializes PON ports."""
        existing = db.query(OpticalOlt).filter(OpticalOlt.name == name.strip()).first()
        if existing:
            raise ValueError(f"OLT with name '{name}' already exists.")

        olt_id = f"olt-{uuid.uuid4().hex[:8]}"
        olt = OpticalOlt(
            id=olt_id,
            name=name.strip(),
            model=model or "Huawei SmartAX MA5800-X7",
            vendor=vendor or "Huawei",
            management_ip=management_ip.strip(),
            mac_address=mac_address.strip(),
            location=location or "Central SCADA Optical Distribution Hub",
            district=district or "DMA-1 Central",
            total_pon_ports=total_pon_ports,
            status="online",
            uplink_bandwidth_gbps=uplink_bandwidth_gbps,
            is_simulated=True
        )
        db.add(olt)
        db.commit()

        # Provision initial ports
        for i in range(1, default_ports_count + 1):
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
                oper_state="up",
                is_simulated=True
            )
            db.add(port)
        db.commit()
        db.refresh(olt)
        return olt

    @staticmethod
    def get_olts(db, search: Optional[str] = None, district: Optional[str] = None, status: Optional[str] = None) -> List[OpticalOlt]:
        """Lists OLT devices matching query filters."""
        q = db.query(OpticalOlt)
        if search:
            s = f"%{search.strip()}%"
            q = q.filter(OpticalOlt.name.ilike(s) | OpticalOlt.management_ip.ilike(s) | OpticalOlt.location.ilike(s))
        if district:
            q = q.filter(OpticalOlt.district == district)
        if status:
            q = q.filter(OpticalOlt.status == status)
        return q.order_by(OpticalOlt.created_at.asc()).all()

    @staticmethod
    def get_olt_by_id(db, olt_id: str) -> Optional[OpticalOlt]:
        return db.query(OpticalOlt).filter(OpticalOlt.id == olt_id).first()

    @staticmethod
    def update_olt(db, olt_id: str, updates: Dict[str, Any]) -> OpticalOlt:
        olt = db.query(OpticalOlt).filter(OpticalOlt.id == olt_id).first()
        if not olt:
            raise ValueError(f"OLT '{olt_id}' not found.")
        for k, v in updates.items():
            if hasattr(olt, k) and v is not None:
                setattr(olt, k, v)
        db.commit()
        db.refresh(olt)
        return olt

    @staticmethod
    def delete_olt(db, olt_id: str) -> bool:
        olt = db.query(OpticalOlt).filter(OpticalOlt.id == olt_id).first()
        if not olt:
            return False
        db.delete(olt)
        db.commit()
        return True

    # ------------------------------------------------------------------------
    # PON Port Management
    # ------------------------------------------------------------------------

    @staticmethod
    def create_pon_port(
        db,
        olt_id: str,
        port_number: str,
        transceiver_class: str = "Class C+",
        tx_optical_power_dbm: float = 4.5,
        rx_sensitivity_dbm: float = -32.0,
        max_split_ratio: int = 64
    ) -> OpticalPonPort:
        """Adds a new PON port to an OLT."""
        olt = db.query(OpticalOlt).filter(OpticalOlt.id == olt_id).first()
        if not olt:
            raise ValueError(f"OLT '{olt_id}' not found.")

        existing = db.query(OpticalPonPort).filter(
            OpticalPonPort.olt_id == olt_id,
            OpticalPonPort.port_number == port_number.strip()
        ).first()
        if existing:
            raise ValueError(f"Port '{port_number}' already exists on OLT '{olt.name}'.")

        port = OpticalPonPort(
            id=f"{olt_id}-pon-{uuid.uuid4().hex[:6]}",
            olt_id=olt_id,
            port_number=port_number.strip(),
            transceiver_class=transceiver_class,
            tx_optical_power_dbm=tx_optical_power_dbm,
            rx_sensitivity_dbm=rx_sensitivity_dbm,
            max_split_ratio=max_split_ratio,
            admin_state="up",
            oper_state="up",
            is_simulated=True
        )
        db.add(port)
        db.commit()
        db.refresh(port)
        return port

    @staticmethod
    def get_pon_ports(db, olt_id: Optional[str] = None) -> List[OpticalPonPort]:
        q = db.query(OpticalPonPort)
        if olt_id:
            q = q.filter(OpticalPonPort.olt_id == olt_id)
        return q.all()

    @staticmethod
    def get_pon_port_by_id(db, port_id: str) -> Optional[OpticalPonPort]:
        return db.query(OpticalPonPort).filter(OpticalPonPort.id == port_id).first()

    # ------------------------------------------------------------------------
    # ONU / ONT Registration & Management
    # ------------------------------------------------------------------------

    @staticmethod
    def register_onu(
        db,
        serial_number: str,
        name: str,
        olt_id: str,
        pon_port_id: str,
        loid: Optional[str] = None,
        model: str = "EchoLife EG8145V5 GPON ONT",
        vendor: str = "Huawei",
        onu_type: str = "ftth_residential",
        subscriber_id: Optional[str] = None,
        building_id: Optional[str] = None,
        apartment_id: Optional[int] = None,
        fiber_distance_km: float = 2.5,
        splitter_ratio: str = "1:32",
        ip_address: str = "10.0.2.100",
        mac_address: str = "52:54:00:88:01:01",
        ethernet_ports: Optional[List[Dict[str, Any]]] = None,
        wifi_config: Optional[Dict[str, Any]] = None
    ) -> OpticalOnu:
        """Registers a new virtual ONU/ONT and computes initial optical link budget."""
        existing = db.query(OpticalOnu).filter(OpticalOnu.serial_number == serial_number.strip().upper()).first()
        if existing:
            raise ValueError(f"ONU Serial Number '{serial_number}' is already registered.")

        port = db.query(OpticalPonPort).filter(OpticalPonPort.id == pon_port_id).first()
        if not port:
            raise ValueError(f"PON Port '{pon_port_id}' not found.")

        # Check split ratio capacity
        current_count = db.query(OpticalOnu).filter(OpticalOnu.pon_port_id == pon_port_id).count()
        if current_count >= port.max_split_ratio:
            raise ValueError(f"PON Port '{port.port_number}' capacity exhausted ({current_count}/{port.max_split_ratio} ONUs registered).")

        budget = calculate_optical_budget(
            tx_power_dbm=port.tx_optical_power_dbm,
            distance_km=fiber_distance_km,
            splitter_ratio=splitter_ratio or "1:32"
        )

        eth_ports = ethernet_ports or [
            {"port": "GE1", "status": "up", "speed_mbps": 1000, "vlan_id": 40, "connected_device": "Resident PC"},
            {"port": "GE2", "status": "up", "speed_mbps": 1000, "vlan_id": 40, "connected_device": "Wi-Fi AP Router"},
            {"port": "GE3", "status": "down", "speed_mbps": 100, "vlan_id": 20, "connected_device": "Smart Water Meter"},
            {"port": "GE4", "status": "down", "speed_mbps": 100, "vlan_id": 1, "connected_device": "Unconnected"}
        ]

        wifi_conf = wifi_config or {
            "enabled": True,
            "ssid": f"NETWATER-Fiber-{serial_number[-4:]}",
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
            id=f"onu-{uuid.uuid4().hex[:8]}",
            serial_number=serial_number.strip().upper(),
            loid=loid.strip() if loid else None,
            name=name.strip(),
            model=model or "EchoLife EG8145V5 GPON ONT",
            vendor=vendor or "Huawei",
            onu_type=onu_type or "ftth_residential",
            olt_id=olt_id,
            pon_port_id=pon_port_id,
            subscriber_id=subscriber_id,
            building_id=building_id,
            apartment_id=apartment_id,
            fiber_distance_km=fiber_distance_km,
            splitter_ratio=splitter_ratio or "1:32",
            rx_optical_power_dbm=budget["rx_optical_power_dbm"],
            tx_optical_power_dbm=2.2,
            optical_loss_db=budget["total_optical_loss_db"],
            added_attenuation_db=0.0,
            status="online",
            ip_address=ip_address or "10.0.2.100",
            mac_address=mac_address or "52:54:00:88:01:01",
            ethernet_ports_json=json.dumps(eth_ports),
            wifi_config_json=json.dumps(wifi_conf),
            is_simulated=True
        )
        db.add(onu)
        db.commit()
        db.refresh(onu)
        return onu

    @staticmethod
    def get_onus(
        db,
        olt_id: Optional[str] = None,
        pon_port_id: Optional[str] = None,
        subscriber_id: Optional[str] = None,
        status: Optional[str] = None,
        onu_type: Optional[str] = None,
        search: Optional[str] = None
    ) -> List[OpticalOnu]:
        """Queries ONUs with optional multi-field filters."""
        q = db.query(OpticalOnu)
        if olt_id:
            q = q.filter(OpticalOnu.olt_id == olt_id)
        if pon_port_id:
            q = q.filter(OpticalOnu.pon_port_id == pon_port_id)
        if subscriber_id:
            q = q.filter(OpticalOnu.subscriber_id == subscriber_id)
        if status:
            q = q.filter(OpticalOnu.status == status)
        if onu_type:
            q = q.filter(OpticalOnu.onu_type == onu_type)
        if search:
            s = f"%{search.strip()}%"
            q = q.filter(
                OpticalOnu.name.ilike(s) |
                OpticalOnu.serial_number.ilike(s) |
                OpticalOnu.ip_address.ilike(s)
            )
        return q.order_by(OpticalOnu.created_at.desc()).all()

    @staticmethod
    def get_onu_by_id(db, onu_id: str) -> Optional[OpticalOnu]:
        return db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()

    @staticmethod
    def update_onu(db, onu_id: str, updates: Dict[str, Any]) -> OpticalOnu:
        """Updates ONU properties and recalculates optical parameters if distance or splitter changes."""
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
        if not onu:
            raise ValueError(f"ONU '{onu_id}' not found.")

        recalc = False
        for k, v in updates.items():
            if hasattr(onu, k) and v is not None:
                setattr(onu, k, v)
                if k in ("fiber_distance_km", "splitter_ratio", "pon_port_id"):
                    recalc = True

        if recalc:
            port = db.query(OpticalPonPort).filter(OpticalPonPort.id == onu.pon_port_id).first()
            OpticalAccessService.recalculate_onu_power(onu, port)

        db.commit()
        db.refresh(onu)
        return onu

    @staticmethod
    def delete_onu(db, onu_id: str) -> bool:
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
        if not onu:
            return False
        db.delete(onu)
        db.commit()
        return True

    @staticmethod
    def assign_subscriber(db, onu_id: str, subscriber_id: str) -> OpticalOnu:
        """Binds a subscriber to an ONU device."""
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
        if not onu:
            raise ValueError(f"ONU '{onu_id}' not found.")
        sub = db.query(Subscriber).filter(Subscriber.id == subscriber_id).first()
        if not sub:
            raise ValueError(f"Subscriber '{subscriber_id}' not found.")
        onu.subscriber_id = sub.id
        if sub.apartment_id:
            onu.apartment_id = sub.apartment_id
            apt = db.query(Apartment).filter(Apartment.id == sub.apartment_id).first()
            if apt:
                onu.building_id = apt.building_id
        db.commit()
        db.refresh(onu)
        return onu

    @staticmethod
    def configure_odn_relationship(
        db,
        onu_id: str,
        pon_port_id: Optional[str] = None,
        fiber_distance_km: Optional[float] = None,
        splitter_ratio: Optional[str] = None,
        added_attenuation_db: Optional[float] = None
    ) -> Dict[str, Any]:
        """Configures optical network relationships (PON port, distance, splitter, attenuation)."""
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
        if not onu:
            raise ValueError(f"ONU '{onu_id}' not found.")

        if pon_port_id:
            port = db.query(OpticalPonPort).filter(OpticalPonPort.id == pon_port_id).first()
            if not port:
                raise ValueError(f"PON Port '{pon_port_id}' not found.")
            onu.pon_port_id = pon_port_id
            onu.olt_id = port.olt_id
        else:
            port = db.query(OpticalPonPort).filter(OpticalPonPort.id == onu.pon_port_id).first()

        if fiber_distance_km is not None:
            if fiber_distance_km <= 0:
                raise ValueError("Fiber distance must be positive.")
            onu.fiber_distance_km = float(fiber_distance_km)

        if splitter_ratio is not None:
            if splitter_ratio not in SPLITTER_LOSS_MAP:
                raise ValueError(f"Invalid splitter ratio '{splitter_ratio}'. Supported: {list(SPLITTER_LOSS_MAP.keys())}")
            onu.splitter_ratio = splitter_ratio

        if added_attenuation_db is not None:
            if added_attenuation_db < 0:
                raise ValueError("Added attenuation cannot be negative.")
            onu.added_attenuation_db = float(added_attenuation_db)

        OpticalAccessService.recalculate_onu_power(onu, port)
        onu.last_status_change = utc_now()
        db.commit()
        db.refresh(onu)

        budget = calculate_optical_budget(
            tx_power_dbm=port.tx_optical_power_dbm if port else 4.5,
            distance_km=onu.fiber_distance_km,
            splitter_ratio=onu.splitter_ratio,
            added_attenuation_db=onu.added_attenuation_db
        )

        return {
            "onu_id": onu.id,
            "serial_number": onu.serial_number,
            "pon_port_id": onu.pon_port_id,
            "fiber_distance_km": onu.fiber_distance_km,
            "splitter_ratio": onu.splitter_ratio,
            "added_attenuation_db": onu.added_attenuation_db,
            "optical_loss_db": onu.optical_loss_db,
            "rx_optical_power_dbm": onu.rx_optical_power_dbm,
            "signal_health": budget["signal_health"],
            "signal_health_label": budget["signal_health_label"],
            "is_simulated": True
        }

    @staticmethod
    def configure_ethernet_ports(db, onu_id: str, ports_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
        if not onu:
            raise ValueError(f"ONU '{onu_id}' not found.")
        onu.set_ethernet_ports(ports_list)
        db.commit()
        return onu.get_ethernet_ports()

    @staticmethod
    def configure_wifi_access(db, onu_id: str, wifi_config: Dict[str, Any]) -> Dict[str, Any]:
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
        if not onu:
            raise ValueError(f"ONU '{onu_id}' not found.")
        current = onu.get_wifi_config()
        current.update(wifi_config)
        onu.set_wifi_config(current)
        db.commit()
        return onu.get_wifi_config()

    @staticmethod
    def get_onu_statistics(db, onu_id: str) -> Dict[str, Any]:
        """Returns deep telemetry and device statistics for a virtual ONU."""
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
        if not onu:
            raise ValueError(f"ONU '{onu_id}' not found.")

        port = db.query(OpticalPonPort).filter(OpticalPonPort.id == onu.pon_port_id).first()
        tx_pow = port.tx_optical_power_dbm if port else 4.5
        rx_sens = port.rx_sensitivity_dbm if port else -32.0

        budget = calculate_optical_budget(
            tx_power_dbm=tx_pow,
            distance_km=onu.fiber_distance_km,
            splitter_ratio=onu.splitter_ratio,
            added_attenuation_db=onu.added_attenuation_db
        )

        margin_db = round(onu.rx_optical_power_dbm - rx_sens, 2)

        rx_pkts = random.randint(12000, 85000)
        tx_pkts = random.randint(8000, 65000)
        rx_bytes = rx_pkts * random.randint(400, 1100)
        tx_bytes = tx_pkts * random.randint(200, 600)
        is_cut = onu.status == "fiber_cut" or onu.rx_optical_power_dbm <= -35.0

        return {
            "onu_id": onu.id,
            "serial_number": onu.serial_number,
            "name": onu.name,
            "status": onu.status,
            "rx_optical_power_dbm": onu.rx_optical_power_dbm,
            "tx_optical_power_dbm": onu.tx_optical_power_dbm,
            "optical_loss_db": onu.optical_loss_db,
            "fiber_distance_km": onu.fiber_distance_km,
            "splitter_ratio": onu.splitter_ratio,
            "added_attenuation_db": onu.added_attenuation_db,
            "signal_health": budget["signal_health"],
            "signal_health_label": budget["signal_health_label"],
            "signal_health_color": budget["signal_health_color"],
            "optical_margin_db": margin_db,
            "rx_bytes": 0 if is_cut else rx_bytes,
            "tx_bytes": 0 if is_cut else tx_bytes,
            "rx_packets": 0 if is_cut else rx_pkts,
            "tx_packets": 0 if is_cut else tx_pkts,
            "rx_errors": random.randint(15, 80) if not is_cut and onu.rx_optical_power_dbm < -28.0 else 0,
            "tx_errors": 0,
            "ethernet_ports": onu.get_ethernet_ports(),
            "wifi_stats": onu.get_wifi_config(),
            "is_simulated": True,
            "disclaimer": "VIRTUAL ACCESS SIMULATION: All optical and packet values are simulated in-software."
        }

    @staticmethod
    def get_olt_statistics(db, olt_id: str) -> Dict[str, Any]:
        """Returns deep telemetry and device statistics for a virtual OLT."""
        olt = db.query(OpticalOlt).filter(OpticalOlt.id == olt_id).first()
        if not olt:
            raise ValueError(f"OLT '{olt_id}' not found.")

        ports = db.query(OpticalPonPort).filter(OpticalPonPort.olt_id == olt.id).all()
        onus = db.query(OpticalOnu).filter(OpticalOnu.olt_id == olt.id).all()

        total_ports = len(ports)
        active_ports = sum(1 for p in ports if p.admin_state == "up" and p.oper_state == "up")
        total_onus = len(onus)
        online_onus = sum(1 for o in onus if o.status == "online")
        offline_onus = total_onus - online_onus

        total_cap = sum(p.max_split_ratio for p in ports)
        utilization = round((total_onus / max(1, total_cap)) * 100, 1)

        throughput = round(random.uniform(2.5, 8.8), 2) if olt.status == "online" else 0.0

        return {
            "olt_id": olt.id,
            "name": olt.name,
            "status": olt.status,
            "total_pon_ports": total_ports,
            "active_pon_ports": active_ports,
            "registered_onus": total_onus,
            "online_onus": online_onus,
            "offline_onus": offline_onus,
            "total_capacity": total_cap,
            "capacity_utilization_pct": utilization,
            "throughput_gbps": throughput,
            "rx_bytes": random.randint(150000000, 850000000),
            "tx_bytes": random.randint(250000000, 950000000),
            "is_simulated": True,
            "disclaimer": "VIRTUAL ACCESS SIMULATION: All optical and packet values are simulated in-software."
        }

    # ------------------------------------------------------------------------
    # Telemetry, Status & Topology
    # ------------------------------------------------------------------------

    @staticmethod
    def get_summary(db) -> Dict[str, Any]:
        """Calculates global optical access statistics and signal health distribution."""
        olts = db.query(OpticalOlt).all()
        pon_ports = db.query(OpticalPonPort).all()
        onus = db.query(OpticalOnu).all()

        total_olts = len(olts)
        online_olts = sum(1 for o in olts if o.status == "online")

        total_ports = len(pon_ports)
        active_ports = sum(1 for p in pon_ports if p.admin_state == "up" and p.oper_state == "up")

        total_onus = len(onus)
        online_onus = sum(1 for o in onus if o.status == "online")
        offline_onus = sum(1 for o in onus if o.status in ("offline", "fiber_cut", "dying_gasp"))

        optimal_count = 0
        marginal_count = 0
        critical_count = 0
        los_count = 0
        total_rx = 0.0
        total_distance = 0.0

        for o in onus:
            total_distance += o.fiber_distance_km
            if o.status == "fiber_cut" or o.rx_optical_power_dbm < -32.0:
                los_count += 1
            else:
                total_rx += o.rx_optical_power_dbm
                if o.rx_optical_power_dbm >= -24.0:
                    optimal_count += 1
                elif o.rx_optical_power_dbm >= -28.0:
                    marginal_count += 1
                else:
                    critical_count += 1

        active_count = max(1, online_onus)
        avg_rx = round(total_rx / active_count, 1) if online_onus > 0 else -35.0
        avg_dist = round(total_distance / max(1, total_onus), 2)

        total_capacity = sum(p.max_split_ratio for p in pon_ports)
        utilization_pct = round((total_onus / max(1, total_capacity)) * 100, 1)

        return {
            "total_olts": total_olts,
            "online_olts": online_olts,
            "total_pon_ports": total_ports,
            "active_pon_ports": active_ports,
            "total_onus": total_onus,
            "online_onus": online_onus,
            "offline_onus": offline_onus,
            "total_pon_capacity": total_capacity,
            "capacity_utilization_pct": utilization_pct,
            "avg_rx_power_dbm": avg_rx,
            "avg_fiber_distance_km": avg_dist,
            "signal_distribution": {
                "optimal": optimal_count,
                "marginal": marginal_count,
                "critical": critical_count,
                "los": los_count
            },
            "is_simulated": True,
            "disclaimer": "VIRTUAL ACCESS SIMULATION: All optical power, loss, and ranging are modeled purely in-software."
        }

    @staticmethod
    def get_topology_tree(db) -> List[Dict[str, Any]]:
        """Returns the full hierarchical tree: OLT -> PON Port -> Splitter -> ONUs."""
        olts = db.query(OpticalOlt).all()
        tree = []

        for olt in olts:
            olt_node = {
                "id": olt.id,
                "name": olt.name,
                "model": olt.model,
                "ip_address": olt.management_ip,
                "location": olt.location,
                "status": olt.status,
                "pon_ports": []
            }

            for p in olt.pon_ports:
                port_onus = db.query(OpticalOnu).filter(OpticalOnu.pon_port_id == p.id).all()
                onus_data = []
                for u in port_onus:
                    sub_name = u.subscriber.full_name if u.subscriber else "Unassigned"
                    sub_acc = u.subscriber.account_number if u.subscriber else None
                    bld_name = u.building.name if u.building else None

                    onus_data.append({
                        "id": u.id,
                        "serial_number": u.serial_number,
                        "name": u.name,
                        "model": u.model,
                        "onu_type": u.onu_type,
                        "status": u.status,
                        "rx_power_dbm": u.rx_optical_power_dbm,
                        "distance_km": u.fiber_distance_km,
                        "splitter_ratio": u.splitter_ratio,
                        "subscriber_name": sub_name,
                        "subscriber_account": sub_acc,
                        "building_name": bld_name,
                        "ip_address": u.ip_address,
                        "ethernet_ports_count": len(u.get_ethernet_ports()),
                        "wifi_enabled": u.get_wifi_config().get("enabled", False),
                        "wifi_ssid": u.get_wifi_config().get("ssid")
                    })

                olt_node["pon_ports"].append({
                    "id": p.id,
                    "port_number": p.port_number,
                    "transceiver_class": p.transceiver_class,
                    "tx_power_dbm": p.tx_optical_power_dbm,
                    "max_split_ratio": p.max_split_ratio,
                    "admin_state": p.admin_state,
                    "oper_state": p.oper_state,
                    "registered_onus_count": len(port_onus),
                    "onus": onus_data
                })

            tree.append(olt_node)

        return tree

    @staticmethod
    def recalculate_onu_power(onu: OpticalOnu, port: OpticalPonPort):
        """Updates an ONU's optical attenuation and Rx power according to ODN physics."""
        tx_pow = port.tx_optical_power_dbm if port else 4.5
        budget = calculate_optical_budget(
            tx_power_dbm=tx_pow,
            distance_km=onu.fiber_distance_km,
            splitter_ratio=onu.splitter_ratio,
            added_attenuation_db=onu.added_attenuation_db
        )
        onu.optical_loss_db = budget["total_optical_loss_db"]
        if onu.status != "fiber_cut":
            onu.rx_optical_power_dbm = budget["rx_optical_power_dbm"]

    # ------------------------------------------------------------------------
    # Fault Injection & Reconnection Simulations
    # ------------------------------------------------------------------------

    @staticmethod
    def simulate_disconnect(db, onu_id: str, reason: str = "fiber_cut") -> Dict[str, Any]:
        """Simulates an optical fiber cut (LOS) or power outage (Dying Gasp)."""
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
        if not onu:
            raise ValueError(f"ONU '{onu_id}' not found.")

        valid_reasons = ("fiber_cut", "dying_gasp", "offline")
        actual_status = reason if reason in valid_reasons else "fiber_cut"

        onu.status = actual_status
        onu.rx_optical_power_dbm = -45.0  # Loss of signal floor
        onu.last_status_change = utc_now()

        # Update Wi-Fi and Ethernet status
        eth = onu.get_ethernet_ports()
        for p in eth:
            p["status"] = "down"
        onu.set_ethernet_ports(eth)

        wifi = onu.get_wifi_config()
        wifi["connected_clients_count"] = 0
        onu.set_wifi_config(wifi)

        db.commit()
        return {
            "onu_id": onu.id,
            "serial_number": onu.serial_number,
            "status": onu.status,
            "rx_optical_power_dbm": onu.rx_optical_power_dbm,
            "optical_loss_db": onu.optical_loss_db,
            "added_attenuation_db": onu.added_attenuation_db,
            "message": f"Simulated {actual_status.upper()} on {onu.serial_number} (Rx: -45.0 dBm LOS).",
            "is_simulated": True
        }

    @staticmethod
    def simulate_reconnect(db, onu_id: str) -> Dict[str, Any]:
        """Simulates physical fiber repair, optical ranging, and GPON registration."""
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
        if not onu:
            raise ValueError(f"ONU '{onu_id}' not found.")

        port = db.query(OpticalPonPort).filter(OpticalPonPort.id == onu.pon_port_id).first()
        if port and port.admin_state == "down":
            raise ValueError(f"Cannot reconnect ONU: Attached PON port '{port.port_number}' is admin down.")

        onu.status = "online"
        onu.added_attenuation_db = 0.0
        onu.last_status_change = utc_now()
        OpticalAccessService.recalculate_onu_power(onu, port)

        # Restore Ethernet & Wi-Fi
        eth = onu.get_ethernet_ports()
        for idx, p in enumerate(eth):
            p["status"] = "up" if idx < 2 else "down"
        onu.set_ethernet_ports(eth)

        wifi = onu.get_wifi_config()
        wifi["enabled"] = True
        wifi["connected_clients_count"] = 3
        onu.set_wifi_config(wifi)

        db.commit()
        return {
            "onu_id": onu.id,
            "serial_number": onu.serial_number,
            "status": onu.status,
            "rx_optical_power_dbm": onu.rx_optical_power_dbm,
            "optical_loss_db": onu.optical_loss_db,
            "added_attenuation_db": onu.added_attenuation_db,
            "message": f"ONU {onu.serial_number} successfully ranged and registered online (Rx: {onu.rx_optical_power_dbm} dBm).",
            "is_simulated": True
        }

    @staticmethod
    def simulate_attenuation(db, onu_id: str, added_attenuation_db: float = 6.0) -> Dict[str, Any]:
        """Simulates fiber macro-bend, dirty connector, or splice degradation."""
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()
        if not onu:
            raise ValueError(f"ONU '{onu_id}' not found.")

        port = db.query(OpticalPonPort).filter(OpticalPonPort.id == onu.pon_port_id).first()
        onu.added_attenuation_db = added_attenuation_db
        OpticalAccessService.recalculate_onu_power(onu, port)
        onu.last_status_change = utc_now()
        db.commit()

        return {
            "onu_id": onu.id,
            "serial_number": onu.serial_number,
            "status": onu.status,
            "added_attenuation_db": added_attenuation_db,
            "rx_optical_power_dbm": onu.rx_optical_power_dbm,
            "optical_loss_db": onu.optical_loss_db,
            "message": f"Injected +{added_attenuation_db} dB optical loss on {onu.serial_number}. New Rx: {onu.rx_optical_power_dbm} dBm.",
            "is_simulated": True
        }

    @staticmethod
    def toggle_pon_port(db, port_id: str, admin_state: Optional[str] = None) -> Dict[str, Any]:
        """Toggles a PON port UP or DOWN, cascading link status to all subtending ONUs."""
        port = db.query(OpticalPonPort).filter(OpticalPonPort.id == port_id).first()
        if not port:
            raise ValueError(f"PON Port '{port_id}' not found.")

        new_state = admin_state if admin_state in ("up", "down") else ("down" if port.admin_state == "up" else "up")
        port.admin_state = new_state
        port.oper_state = new_state

        attached_onus = db.query(OpticalOnu).filter(OpticalOnu.pon_port_id == port.id).all()
        for onu in attached_onus:
            if new_state == "down":
                onu.status = "offline"
                onu.rx_optical_power_dbm = -45.0
            else:
                onu.status = "online"
                OpticalAccessService.recalculate_onu_power(onu, port)

        db.commit()
        return {
            "port_id": port.id,
            "port_number": port.port_number,
            "admin_state": port.admin_state,
            "oper_state": port.oper_state,
            "affected_onus_count": len(attached_onus),
            "message": f"Port '{port.port_number}' set to {new_state.upper()}. {len(attached_onus)} subtending ONUs updated.",
            "is_simulated": True
        }


# Unified SubscriberAccessEngine class
class SubscriberAccessEngine:
    """Unified professional Subscriber Access Network & FTTH/GPON Simulation Engine."""
    calculate_optical_budget = staticmethod(calculate_optical_budget)
    create_olt = staticmethod(OpticalAccessService.create_olt)
    get_olts = staticmethod(OpticalAccessService.get_olts)
    get_olt_by_id = staticmethod(OpticalAccessService.get_olt_by_id)
    update_olt = staticmethod(OpticalAccessService.update_olt)
    delete_olt = staticmethod(OpticalAccessService.delete_olt)
    create_pon_port = staticmethod(OpticalAccessService.create_pon_port)
    get_pon_ports = staticmethod(OpticalAccessService.get_pon_ports)
    get_pon_port_by_id = staticmethod(OpticalAccessService.get_pon_port_by_id)
    register_onu = staticmethod(OpticalAccessService.register_onu)
    get_onus = staticmethod(OpticalAccessService.get_onus)
    get_onu_by_id = staticmethod(OpticalAccessService.get_onu_by_id)
    update_onu = staticmethod(OpticalAccessService.update_onu)
    delete_onu = staticmethod(OpticalAccessService.delete_onu)
    assign_subscriber = staticmethod(OpticalAccessService.assign_subscriber)
    configure_odn_relationship = staticmethod(OpticalAccessService.configure_odn_relationship)
    configure_ethernet_ports = staticmethod(OpticalAccessService.configure_ethernet_ports)
    configure_wifi_access = staticmethod(OpticalAccessService.configure_wifi_access)
    get_onu_statistics = staticmethod(OpticalAccessService.get_onu_statistics)
    get_olt_statistics = staticmethod(OpticalAccessService.get_olt_statistics)
    simulate_disconnect = staticmethod(OpticalAccessService.simulate_disconnect)
    simulate_reconnect = staticmethod(OpticalAccessService.simulate_reconnect)
    simulate_attenuation = staticmethod(OpticalAccessService.simulate_attenuation)
    toggle_pon_port = staticmethod(OpticalAccessService.toggle_pon_port)
    get_summary = staticmethod(OpticalAccessService.get_summary)
    get_topology_tree = staticmethod(OpticalAccessService.get_topology_tree)


optical_service = OpticalAccessService()
