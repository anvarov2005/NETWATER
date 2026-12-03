import asyncio
import logging
import math
import random
import time
import uuid
from collections import deque
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Set, Tuple

from backend.app.database import SessionLocal
from backend.app.services.optical_service import (
    OpticalAccessService,
    SubscriberAccessEngine,
    calculate_optical_budget
)
from backend.app.services.subnet_service import (
    validate_ipv4,
    is_valid_ipv4,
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
    SubnetEngine
)

logger = logging.getLogger("netwater.network")


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def is_same_subnet(ip1: str, ip2: str, mask: str = "255.255.255.0") -> bool:
    """Checks whether two IPv4 addresses belong to the same IP subnet."""
    try:
        return (ip_to_int(ip1) & ip_to_int(mask)) == (ip_to_int(ip2) & ip_to_int(mask))
    except Exception:
        return False


class NetworkSimulator:
    """
    Software-only Industrial SCADA Network Simulation & Packet Routing Engine.
    Simulates:
    - Virtual device states: online, offline, rebooting, degraded, maintenance.
    - Virtual network links & physical interfaces/ports (eth0, eth1, ge0/1, wlan0).
    - Port operational states (up/down) and real-time RX/TX packet/byte/error counters.
    - Software packet-routing model with configurable IP addresses, subnets, and gateways.
    - Hop-by-hop packet transmission with latency, jitter, and packet loss.
    - Ping (ICMP Echo) simulation with statistical min/avg/max/stddev RTT.
    - Hop traceroute simulation.
    - Connection failure scenarios (cable cut, congestion, warm reboot blackout, port flapping).
    - Device restart simulation with reboot countdowns and automated recovery.
    - In-app network event logging with severity tags.

    COMMUNICATION OCCURS EXCLUSIVELY INSIDE THE APPLICATION (SOFTWARE MODEL).
    ALL RESULTS ARE MARKED IS_SIMULATED=TRUE TO DISTINGUISH FROM PHYSICAL MEASUREMENTS.
    """

    def __init__(self):
        self.is_running = False
        self.tick_interval = 1.0
        self._task: Optional[asyncio.Task] = None

        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.links: Dict[str, Dict[str, Any]] = {}
        self.node_ports: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self.rebooting_devices: Dict[str, float] = {}  # node_id -> finish_timestamp
        self.event_log: deque = deque(maxlen=500)      # Circular buffer of network events
        self.vlans: Dict[int, Dict[str, Any]] = {}
        self.dhcp_pools: Dict[str, Dict[str, Any]] = {}
        self.dhcp_leases: Dict[str, Dict[str, Any]] = {}

        self._init_default_vlans_and_pools()
        self._init_default_topology()

    def _init_default_vlans_and_pools(self):
        """Initializes canonical OT VLANs and DHCP pools in simulation memory."""
        self.vlans = {
            1: {
                "id": "vlan-1",
                "vlan_id": 1,
                "name": "Default Management LAN",
                "description": "Default unsegmented OT management and switch coordination",
                "subnet_cidr": "10.0.0.0/24",
                "gateway_ip": "10.0.0.1",
                "dhcp_enabled": True,
                "is_active": True,
                "is_simulated": True
            },
            10: {
                "id": "vlan-10",
                "vlan_id": 10,
                "name": "SCADA Core OT Primary",
                "description": "High-security SCADA master servers, historians, and primary core routers",
                "subnet_cidr": "10.0.1.0/24",
                "gateway_ip": "10.0.1.1",
                "dhcp_enabled": False,
                "is_active": True,
                "is_simulated": True
            },
            20: {
                "id": "vlan-20",
                "vlan_id": 20,
                "name": "Smart Water Metering (IoT)",
                "description": "LoRaWAN and cellular Smart Water Meters telemetry ingest",
                "subnet_cidr": "10.0.2.0/24",
                "gateway_ip": "10.0.2.1",
                "dhcp_enabled": True,
                "is_active": True,
                "is_simulated": True
            },
            30: {
                "id": "vlan-30",
                "vlan_id": 30,
                "name": "District Metered Areas (DMA)",
                "description": "DMA flowmeters, pressure boosting pumps, and valve actuators",
                "subnet_cidr": "10.0.3.0/24",
                "gateway_ip": "10.0.3.1",
                "dhcp_enabled": True,
                "is_active": True,
                "is_simulated": True
            },
            40: {
                "id": "vlan-40",
                "vlan_id": 40,
                "name": "Dispatcher Workstations",
                "description": "Central control room dispatcher PCs and engineering workstations",
                "subnet_cidr": "10.0.4.0/24",
                "gateway_ip": "10.0.4.1",
                "dhcp_enabled": True,
                "is_active": True,
                "is_simulated": True
            }
        }
        self.dhcp_pools = {
            "pool-smart-meters": {
                "id": "pool-smart-meters",
                "name": "Smart Water Meters Dynamic Pool",
                "vlan_id": 20,
                "subnet_cidr": "10.0.2.0/24",
                "gateway_ip": "10.0.2.1",
                "range_start": "10.0.2.50",
                "range_end": "10.0.2.200",
                "dns_servers": "10.0.0.1,1.1.1.1",
                "lease_time_seconds": 86400,
                "is_simulated": True
            },
            "pool-dispatch-pcs": {
                "id": "pool-dispatch-pcs",
                "name": "Dispatcher Workstations Dynamic Pool",
                "vlan_id": 40,
                "subnet_cidr": "10.0.4.0/24",
                "gateway_ip": "10.0.4.1",
                "range_start": "10.0.4.10",
                "range_end": "10.0.4.100",
                "dns_servers": "10.0.0.1,8.8.8.8",
                "lease_time_seconds": 28800,
                "is_simulated": True
            }
        }

    def _init_default_topology(self):
        """Initializes SCADA OT network nodes, ports, and interconnects."""
        self.nodes = {
            "GW-CORE": {
                "id": "GW-CORE",
                "name": "Central SCADA Master Gateway",
                "name_uz": "Markaziy SCADA asosiy shlyuzi",
                "name_ru": "Центральный главный шлюз SCADA",
                "node_type": "gateway",
                "ip_address": "10.0.0.1",
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.0.1",
                "mac_address": "52:54:00:12:34:01",
                "protocol": "Ethernet-10G",
                "status": "online",
                "cpu_load": 18.4,
                "memory_load": 32.1,
                "pos_x": 480,
                "pos_y": 70,
                "device_id": None
            },
            "RTR-SUB01": {
                "id": "RTR-SUB01",
                "name": "Intake & DMA-1 Substation Router",
                "name_uz": "Suv olish va DMA-1 kichik stansiya yo'riqlagichi",
                "name_ru": "Маршрутизатор подстанции водозабора и DMA-1",
                "node_type": "router",
                "ip_address": "10.0.1.1",
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.0.1",
                "mac_address": "52:54:00:12:34:02",
                "protocol": "Industrial-Ethernet",
                "status": "online",
                "cpu_load": 22.0,
                "memory_load": 28.5,
                "pos_x": 260,
                "pos_y": 180,
                "device_id": None
            },
            "RTR-SUB02": {
                "id": "RTR-SUB02",
                "name": "Industrial & Residential Substation Router",
                "name_uz": "Sanoat va aholi hududi yo'riqlagichi",
                "name_ru": "Маршрутизатор промзоны и жилого массива",
                "node_type": "router",
                "ip_address": "10.0.2.1",
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.0.1",
                "mac_address": "52:54:00:12:34:03",
                "protocol": "Industrial-Ethernet",
                "status": "online",
                "cpu_load": 24.5,
                "memory_load": 31.0,
                "pos_x": 700,
                "pos_y": 180,
                "device_id": None
            },
            "RTU-INTAKE": {
                "id": "RTU-INTAKE",
                "name": "Intake Station RTU / PLC",
                "name_uz": "Suv qabul qilish stansiyasi RTU / PLC",
                "name_ru": "РТУ / ПЛК станции водозабора",
                "node_type": "rtu",
                "ip_address": "10.0.1.10",
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.1.1",
                "mac_address": "52:54:00:12:34:10",
                "protocol": "Modbus-TCP",
                "status": "online",
                "cpu_load": 14.2,
                "memory_load": 19.8,
                "pos_x": 120,
                "pos_y": 300,
                "device_id": "PUMP-01"
            },
            "RTU-DMA1": {
                "id": "RTU-DMA1",
                "name": "DMA-1 Center District RTU",
                "name_uz": "DMA-1 markaziy hudud RTU",
                "name_ru": "РТУ центрального района DMA-1",
                "node_type": "rtu",
                "ip_address": "10.0.1.20",
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.1.1",
                "mac_address": "52:54:00:12:34:20",
                "protocol": "Modbus-TCP",
                "status": "online",
                "cpu_load": 15.0,
                "memory_load": 21.0,
                "pos_x": 340,
                "pos_y": 300,
                "device_id": "FM-02"
            },
            "RTU-DMA2": {
                "id": "RTU-DMA2",
                "name": "DMA-2 Industrial District RTU",
                "name_uz": "DMA-2 sanoat hududi RTU",
                "name_ru": "РТУ промышленного сектора DMA-2",
                "node_type": "rtu",
                "ip_address": "10.0.2.10",
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.2.1",
                "mac_address": "52:54:00:12:34:30",
                "protocol": "Modbus-TCP",
                "status": "online",
                "cpu_load": 16.5,
                "memory_load": 22.4,
                "pos_x": 580,
                "pos_y": 300,
                "device_id": "FM-03"
            },
            "LORA-GW-01": {
                "id": "LORA-GW-01",
                "name": "LoRaWAN 868MHz Gateway (DMA-3)",
                "name_uz": "LoRaWAN 868MGts shlyuz (DMA-3)",
                "name_ru": "Шлюз LoRaWAN 868МГц (DMA-3)",
                "node_type": "access_point",
                "ip_address": "10.0.2.40",
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.2.1",
                "mac_address": "52:54:00:12:34:40",
                "protocol": "LoRaWAN-GW",
                "status": "online",
                "cpu_load": 28.0,
                "memory_load": 35.0,
                "pos_x": 820,
                "pos_y": 300,
                "device_id": "FM-04"
            },
            "MESH-REP-01": {
                "id": "MESH-REP-01",
                "name": "Wireless Mesh Tactical Repeater",
                "name_uz": "Simsiz mesh taktik takrorlagich",
                "name_ru": "Беспроводной mesh ретранслятор",
                "node_type": "access_point",
                "ip_address": "10.0.2.45",
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.2.40",
                "mac_address": "52:54:00:12:34:45",
                "protocol": "Wireless-Mesh",
                "status": "online",
                "cpu_load": 11.0,
                "memory_load": 16.0,
                "pos_x": 740,
                "pos_y": 420,
                "device_id": "PS-04"
            },
            "NODE-WQ": {
                "id": "NODE-WQ",
                "name": "Water Quality Edge Telemetry Node",
                "name_uz": "Suv sifati chekka telemetriya tuguni",
                "name_ru": "Пограничный узел анализа качества воды",
                "node_type": "pc",
                "ip_address": "10.0.1.50",
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.1.1",
                "mac_address": "52:54:00:12:34:50",
                "protocol": "MQTT-IoT",
                "status": "online",
                "cpu_load": 8.0,
                "memory_load": 12.0,
                "pos_x": 200,
                "pos_y": 420,
                "device_id": "WQ-01"
            }
        }

        self.links = {
            "LINK-01": {
                "id": "LINK-01",
                "source_node_id": "GW-CORE",
                "target_node_id": "RTR-SUB01",
                "source_port_id": "eth1",
                "target_port_id": "eth0",
                "link_type": "fiber",
                "bandwidth_kbps": 100000.0,
                "latency_ms": 1.2,
                "jitter_ms": 0.2,
                "packet_loss_pct": 0.0,
                "traffic_kbps": 420.0,
                "status": "healthy"
            },
            "LINK-02": {
                "id": "LINK-02",
                "source_node_id": "GW-CORE",
                "target_node_id": "RTR-SUB02",
                "source_port_id": "eth2",
                "target_port_id": "eth0",
                "link_type": "fiber",
                "bandwidth_kbps": 100000.0,
                "latency_ms": 1.4,
                "jitter_ms": 0.2,
                "packet_loss_pct": 0.0,
                "traffic_kbps": 380.0,
                "status": "healthy"
            },
            "LINK-03": {
                "id": "LINK-03",
                "source_node_id": "RTR-SUB01",
                "target_node_id": "RTU-INTAKE",
                "source_port_id": "eth1",
                "target_port_id": "eth0",
                "link_type": "ethernet",
                "bandwidth_kbps": 10000.0,
                "latency_ms": 3.8,
                "jitter_ms": 0.5,
                "packet_loss_pct": 0.0,
                "traffic_kbps": 115.0,
                "status": "healthy"
            },
            "LINK-04": {
                "id": "LINK-04",
                "source_node_id": "RTR-SUB01",
                "target_node_id": "RTU-DMA1",
                "source_port_id": "eth2",
                "target_port_id": "eth0",
                "link_type": "ethernet",
                "bandwidth_kbps": 10000.0,
                "latency_ms": 4.1,
                "jitter_ms": 0.6,
                "packet_loss_pct": 0.0,
                "traffic_kbps": 95.0,
                "status": "healthy"
            },
            "LINK-05": {
                "id": "LINK-05",
                "source_node_id": "RTR-SUB02",
                "target_node_id": "RTU-DMA2",
                "source_port_id": "eth1",
                "target_port_id": "eth0",
                "link_type": "ethernet",
                "bandwidth_kbps": 10000.0,
                "latency_ms": 4.5,
                "jitter_ms": 0.5,
                "packet_loss_pct": 0.0,
                "traffic_kbps": 110.0,
                "status": "healthy"
            },
            "LINK-06": {
                "id": "LINK-06",
                "source_node_id": "RTR-SUB02",
                "target_node_id": "LORA-GW-01",
                "source_port_id": "eth2",
                "target_port_id": "eth0",
                "link_type": "ethernet",
                "bandwidth_kbps": 10000.0,
                "latency_ms": 6.2,
                "jitter_ms": 0.9,
                "packet_loss_pct": 0.0,
                "traffic_kbps": 160.0,
                "status": "healthy"
            },
            "LINK-07": {
                "id": "LINK-07",
                "source_node_id": "LORA-GW-01",
                "target_node_id": "MESH-REP-01",
                "source_port_id": "wlan0",
                "target_port_id": "wlan0",
                "link_type": "wireless",
                "bandwidth_kbps": 250.0,
                "latency_ms": 45.0,
                "jitter_ms": 8.0,
                "packet_loss_pct": 0.5,
                "traffic_kbps": 28.0,
                "status": "healthy"
            },
            "LINK-08": {
                "id": "LINK-08",
                "source_node_id": "RTU-INTAKE",
                "target_node_id": "NODE-WQ",
                "source_port_id": "eth1",
                "target_port_id": "eth0",
                "link_type": "ethernet",
                "bandwidth_kbps": 1000.0,
                "latency_ms": 5.0,
                "jitter_ms": 0.8,
                "packet_loss_pct": 0.0,
                "traffic_kbps": 42.0,
                "status": "healthy"
            },
            # Redundant Inter-Substation Backup Link (Failover Trunk)
            "LINK-09": {
                "id": "LINK-09",
                "source_node_id": "RTR-SUB01",
                "target_node_id": "RTR-SUB02",
                "source_port_id": "eth3",
                "target_port_id": "eth3",
                "link_type": "fiber",
                "bandwidth_kbps": 50000.0,
                "latency_ms": 2.5,
                "jitter_ms": 0.4,
                "packet_loss_pct": 0.0,
                "traffic_kbps": 35.0,
                "status": "healthy"
            }
        }

        # Initialize virtual ports for each node
        for nid in self.nodes:
            self._init_node_ports(nid)

        # Log system boot event
        self.log_event(
            severity="info",
            event_type="simulation_started",
            message="NETWATER Software Network Simulation Engine initialized.",
            message_uz="NETWATER dasturiy tarmoq simulyatsiya dvigateli ishga tushirildi.",
            message_ru="Программный движок симуляции сети NETWATER успешно запущен."
        )

    def _init_node_ports(self, node_id: str):
        """Generates realistic virtual interfaces/ports for a node based on its type."""
        node = self.nodes.get(node_id, {})
        ntype = node.get("node_type", "router")
        base_mac = node.get("mac_address", "52:54:00:12:34:00")
        ip = node.get("ip_address", "10.0.0.1")
        mask = node.get("subnet_mask", "255.255.255.0")
        gw = node.get("gateway_ip", "10.0.0.1")

        ports = {}
        if ntype in ("gateway", "router"):
            port_names = ["eth0", "eth1", "eth2", "eth3"]
        elif ntype == "switch":
            port_names = ["ge0/1", "ge0/2", "ge0/3", "ge0/4"]
        elif ntype == "server":
            port_names = ["eth0", "eth1"]
        elif ntype in ("pc", "rtu"):
            port_names = ["eth0", "eth1"]
        elif ntype in ("access_point", "repeater"):
            port_names = ["eth0", "wlan0"]
        else:
            port_names = ["eth0", "eth1"]

        # Initial VLAN and port mode assignment
        if ntype in ("gateway", "router"):
            default_vlan = 1
            port_mode = "trunk"
            allowed_vlans = [1, 10, 20, 30, 40]
        elif ip.startswith("10.0.1."):
            default_vlan = 10
            port_mode = "access"
            allowed_vlans = [10]
        elif ip.startswith("10.0.2."):
            default_vlan = 20
            port_mode = "access"
            allowed_vlans = [20]
        elif ip.startswith("10.0.3."):
            default_vlan = 30
            port_mode = "access"
            allowed_vlans = [30]
        elif ip.startswith("10.0.4."):
            default_vlan = 40
            port_mode = "access"
            allowed_vlans = [40]
        else:
            default_vlan = 1
            port_mode = "access"
            allowed_vlans = [1]

        for idx, pname in enumerate(port_names):
            mac_parts = base_mac.split(":")
            if len(mac_parts) == 6:
                try:
                    last_val = (int(mac_parts[-1], 16) + idx) % 256
                    port_mac = f"{':'.join(mac_parts[:5])}:{last_val:02x}"
                except Exception:
                    port_mac = f"52:54:00:12:{idx:02x}:01"
            else:
                port_mac = f"52:54:00:12:{idx:02x}:01"

            ports[pname] = {
                "port_id": pname,
                "name": f"GigabitEthernet {pname}" if "eth" in pname else f"Interface {pname}",
                "mac_address": port_mac,
                "ip_address": ip if idx == 0 else None,
                "subnet_mask": mask,
                "gateway": gw,
                "vlan_id": default_vlan,
                "port_mode": port_mode,
                "allowed_vlans": list(allowed_vlans),
                "speed_mbps": 10000.0 if ntype == "gateway" else (54.0 if "wlan" in pname else 1000.0),
                "admin_state": "up",
                "oper_state": "up",
                "connected_link_id": None,
                "connected_peer": None,
                "rx_packets": random.randint(120, 850),
                "tx_packets": random.randint(130, 920),
                "rx_bytes": random.randint(24000, 150000),
                "tx_bytes": random.randint(26000, 160000),
                "rx_dropped": 0,
                "tx_dropped": 0,
                "rx_errors": 0,
                "tx_errors": 0,
                "is_simulated": True
            }

        self.node_ports[node_id] = ports
        self._refresh_port_connections_for_node(node_id)

    def _refresh_port_connections_for_node(self, node_id: str):
        """Binds links to ports and updates oper_state."""
        if node_id not in self.node_ports:
            return

        ports = self.node_ports[node_id]
        for p in ports.values():
            p["connected_link_id"] = None
            p["connected_peer"] = None

        for link in self.links.values():
            if link["source_node_id"] == node_id:
                pname = link.get("source_port_id") or "eth0"
                if pname in ports:
                    ports[pname]["connected_link_id"] = link["id"]
                    ports[pname]["connected_peer"] = f"{link['target_node_id']}:{link.get('target_port_id', 'eth0')}"
                    ports[pname]["oper_state"] = "up" if ports[pname]["admin_state"] == "up" and link["status"] != "severed" else "down"
            elif link["target_node_id"] == node_id:
                pname = link.get("target_port_id") or "eth0"
                if pname in ports:
                    ports[pname]["connected_link_id"] = link["id"]
                    ports[pname]["connected_peer"] = f"{link['source_node_id']}:{link.get('source_port_id', 'eth0')}"
                    ports[pname]["oper_state"] = "up" if ports[pname]["admin_state"] == "up" and link["status"] != "severed" else "down"

    def get_node_ports(self, node_id: str) -> List[Dict[str, Any]]:
        """Returns the list of virtual ports and real-time statistics for a node."""
        if node_id not in self.node_ports:
            self._init_node_ports(node_id)
        self._refresh_port_connections_for_node(node_id)
        return list(self.node_ports.get(node_id, {}).values())

    def toggle_port(self, node_id: str, port_id: str, admin_state: Optional[str] = None) -> Dict[str, Any]:
        """Toggles or sets the administrative state (up/down) of a virtual port."""
        if node_id not in self.nodes:
            raise ValueError(f"Node '{node_id}' does not exist.")
        if node_id not in self.node_ports:
            self._init_node_ports(node_id)

        ports = self.node_ports[node_id]
        if port_id not in ports:
            raise ValueError(f"Port '{port_id}' not found on node '{node_id}'.")

        port = ports[port_id]
        new_state = admin_state if admin_state in ("up", "down") else ("down" if port["admin_state"] == "up" else "up")
        port["admin_state"] = new_state
        port["oper_state"] = "up" if new_state == "up" else "down"

        # Log network event
        self.log_event(
            severity="warning" if new_state == "down" else "info",
            event_type="port_state_change",
            source_node_id=node_id,
            message=f"Port {port_id} on {node_id} administratively set to {new_state.upper()}.",
            message_uz=f"{node_id} qurilmasidagi {port_id} porti {new_state.upper()} holatiga o'tkazildi.",
            message_ru=f"Порт {port_id} на узле {node_id} переведен в состояние {new_state.upper()}.",
            details={"node_id": node_id, "port_id": port_id, "admin_state": new_state}
        )

        self._refresh_port_connections_for_node(node_id)
        self._recompute_reachability()
        return port

    def set_node_ip_config(
        self,
        node_id: str,
        ip_address: Optional[str] = None,
        subnet_mask: Optional[str] = None,
        gateway_ip: Optional[str] = None,
        validate: bool = False
    ) -> Dict[str, Any]:
        """Configures IP routing parameters for a virtual device."""
        if node_id not in self.nodes:
            raise ValueError(f"Node '{node_id}' does not exist.")

        node = self.nodes[node_id]

        if validate:
            if ip_address:
                valid_ip, err_ip = validate_ipv4(ip_address)
                if not valid_ip:
                    raise ValueError(f"Invalid IP address: {err_ip}")
            if subnet_mask:
                if not is_valid_netmask(subnet_mask):
                    raise ValueError(f"Invalid subnet mask: {subnet_mask}")
            if gateway_ip:
                valid_gw, err_gw = validate_ipv4(gateway_ip)
                if not valid_gw:
                    raise ValueError(f"Invalid gateway IP: {err_gw}")
                eff_ip = ip_address.strip() if ip_address else node.get("ip_address", "10.0.0.1")
                eff_mask = subnet_mask.strip() if subnet_mask else node.get("subnet_mask", "255.255.255.0")
                if not is_same_subnet(eff_ip, gateway_ip, eff_mask):
                    raise ValueError(f"Gateway IP '{gateway_ip}' does not belong to node's subnet ({eff_ip}/{eff_mask}).")

        if ip_address is not None:
            node["ip_address"] = ip_address.strip()
        if subnet_mask is not None:
            node["subnet_mask"] = subnet_mask.strip()
        if gateway_ip is not None:
            node["gateway_ip"] = gateway_ip.strip()

        # Update primary port IP as well
        if node_id in self.node_ports:
            first_port = next(iter(self.node_ports[node_id].values()), None)
            if first_port:
                first_port["ip_address"] = node["ip_address"]
                first_port["subnet_mask"] = node.get("subnet_mask", "255.255.255.0")
                first_port["gateway"] = node.get("gateway_ip")

        self.log_event(
            severity="info",
            event_type="ip_reconfigured",
            source_node_id=node_id,
            message=f"IP configuration updated for {node_id}: {node.get('ip_address')}/{node.get('subnet_mask')} (GW: {node.get('gateway_ip')})",
            message_uz=f"{node_id} uchun IP konfiguratsiyasi yangilandi: {node.get('ip_address')}",
            message_ru=f"Конфигурация IP для {node_id} обновлена: {node.get('ip_address')}"
        )
        return node

    configure_node_ip = set_node_ip_config

    def configure_node_gateway(
        self,
        node_id: str,
        gateway_ip: str,
        subnet_mask: Optional[str] = None,
        validate: bool = True
    ) -> Dict[str, Any]:
        """Configures the default gateway IP on a simulated node."""
        return self.set_node_ip_config(node_id, gateway_ip=gateway_ip, subnet_mask=subnet_mask, validate=validate)

    def restart_device(self, node_id: str, duration_seconds: int = 6) -> Dict[str, Any]:
        """
        Simulates warm device reboot.
        The device enters 'rebooting' state for the requested duration, during which all traffic
        routed to or through it is dropped. Automatically recovers to 'online'.
        """
        if node_id not in self.nodes:
            raise ValueError(f"Node '{node_id}' does not exist.")

        node = self.nodes[node_id]
        node["status"] = "rebooting"
        node["cpu_load"] = 98.5
        finish_time = time.time() + duration_seconds
        self.rebooting_devices[node_id] = finish_time

        self.log_event(
            severity="warning",
            event_type="device_reboot",
            source_node_id=node_id,
            message=f"Device {node_id} restart initiated. Blackout duration: {duration_seconds}s.",
            message_uz=f"{node_id} qurilmasini qayta yuklash boshlandi. Davomiyligi: {duration_seconds} soniya.",
            message_ru=f"Перезагрузка устройства {node_id} начата. Длительность: {duration_seconds}с.",
            details={"node_id": node_id, "duration_seconds": duration_seconds}
        )

        self._recompute_reachability()
        return {
            "node_id": node_id,
            "status": "rebooting",
            "reboot_seconds": duration_seconds,
            "message": f"Device {node_id} is rebooting. It will be unreachable for {duration_seconds} seconds.",
            "is_simulated": True
        }

    def resolve_node_by_ip_or_id(self, identifier: Optional[str]) -> Optional[Dict[str, Any]]:
        """Resolves a node dictionary by ID or by its IP address."""
        if not identifier:
            return None
        ident = identifier.strip()
        if ident in self.nodes:
            return self.nodes[ident]
        for node in self.nodes.values():
            if node.get("ip_address") == ident:
                return node
        return None

    def find_active_path(self, source_id: str, target_id: str) -> Optional[List[Dict[str, Any]]]:
        """
        Calculates the active network path between source and target nodes using BFS.
        Verifies:
        - Node states (online / degraded). Rebooting or offline nodes cannot route.
        - Link conditions (must not be severed).
        - Port admin states (must be UP on both ends).
        Returns a list of hop step descriptors.
        """
        if source_id == target_id:
            return [{"node_id": source_id, "link_id": None, "hop_latency_ms": 0.1}]

        if source_id not in self.nodes or target_id not in self.nodes:
            return None

        # Build active adjacency graph
        adj: Dict[str, List[Tuple[str, str, Dict[str, Any]]]] = {nid: [] for nid in self.nodes}
        for link in self.links.values():
            if link["status"] == "severed":
                continue

            s = link["source_node_id"]
            t = link["target_node_id"]
            if s not in self.nodes or t not in self.nodes:
                continue

            # Verify ports are UP
            s_port = self.node_ports.get(s, {}).get(link.get("source_port_id", "eth0"), {})
            t_port = self.node_ports.get(t, {}).get(link.get("target_port_id", "eth0"), {})
            if s_port.get("admin_state") == "down" or t_port.get("admin_state") == "down":
                continue

            # Check L2 VLAN isolation on access-to-access port links:
            # If both ports are access mode and neither node is a router/gateway,
            # different VLAN IDs isolate traffic.
            s_mode = s_port.get("port_mode", "access")
            t_mode = t_port.get("port_mode", "access")
            s_vlan = s_port.get("vlan_id", 1)
            t_vlan = t_port.get("vlan_id", 1)
            s_type = self.nodes.get(s, {}).get("node_type")
            t_type = self.nodes.get(t, {}).get("node_type")

            if s_mode == "access" and t_mode == "access":
                if s_vlan != t_vlan and s_type not in ("gateway", "router") and t_type not in ("gateway", "router"):
                    continue
            elif s_mode == "trunk" and t_mode == "access":
                allowed = s_port.get("allowed_vlans", [1])
                if t_vlan not in allowed and t_type not in ("gateway", "router"):
                    continue
            elif t_mode == "trunk" and s_mode == "access":
                allowed = t_port.get("allowed_vlans", [1])
                if s_vlan not in allowed and s_type not in ("gateway", "router"):
                    continue

            adj[s].append((t, link["id"], link))
            adj[t].append((s, link["id"], link))

        queue: List[Tuple[str, List[Dict[str, Any]]]] = [
            (source_id, [{"node_id": source_id, "link_id": None, "hop_latency_ms": 0.0}])
        ]
        visited: Set[str] = {source_id}

        while queue:
            curr_id, path = queue.pop(0)
            if curr_id == target_id:
                return path

            curr_node = self.nodes.get(curr_id, {})
            # If intermediate node is rebooting or offline, it cannot forward packets
            if curr_id != source_id and curr_node.get("status") in ("offline", "rebooting"):
                continue

            for next_id, link_id, link in adj.get(curr_id, []):
                if next_id not in visited:
                    visited.add(next_id)
                    lat = float(link.get("latency_ms", 1.0))
                    new_path = list(path)
                    new_path.append({
                        "node_id": next_id,
                        "link_id": link_id,
                        "hop_latency_ms": lat,
                        "link_type": link.get("link_type", "ethernet")
                    })
                    queue.append((next_id, new_path))

        return None

    def route_packet(self, source_id: str, target_id: str, packet_size_bytes: int = 64, timeout_ms: float = 1000.0) -> Dict[str, Any]:
        """
        Simulates the transmission of a single packet from source to target.
        Applies routing model, hop latency, jitter, packet loss drops, and updates interface counters.
        """
        src_node = self.nodes.get(source_id)
        tgt_node = self.nodes.get(target_id)

        if not src_node:
            return {"success": False, "status": "Host Unreachable", "error": f"Source node '{source_id}' does not exist.", "rtt_ms": None}
        if not tgt_node:
            return {"success": False, "status": "Host Unreachable", "error": f"Target node '{target_id}' does not exist.", "rtt_ms": None}

        # Check source node status
        if src_node.get("status") == "rebooting":
            return {"success": False, "status": "Host Rebooting", "error": f"Source {source_id} is currently rebooting.", "rtt_ms": None}
        if src_node.get("status") == "offline":
            return {"success": False, "status": "Host Offline", "error": f"Source {source_id} is offline.", "rtt_ms": None}

        # Check target node status
        if tgt_node.get("status") == "rebooting":
            return {"success": False, "status": "Target Rebooting", "error": f"Destination {target_id} is currently rebooting.", "rtt_ms": None}
        if tgt_node.get("status") == "offline":
            return {"success": False, "status": "Destination Unreachable", "error": f"Destination {target_id} is offline.", "rtt_ms": None}

        # Subnet & Gateway Routing Check
        src_ip = src_node.get("ip_address")
        tgt_ip = tgt_node.get("ip_address")
        src_mask = src_node.get("subnet_mask", "255.255.255.0")
        src_gw = src_node.get("gateway_ip")
        src_type = src_node.get("node_type", "rtu")

        if src_ip and tgt_ip:
            same_subnet = is_same_subnet(src_ip, tgt_ip, src_mask)
            if not same_subnet and src_type not in ("gateway", "router"):
                # Remote subnet: node must have a default gateway configured on its local subnet
                if not src_gw or src_gw.strip() == "":
                    return {
                        "success": False,
                        "status": "No Route to Host",
                        "error": f"Node '{source_id}' has no default gateway configured to reach destination subnet ({tgt_ip}).",
                        "rtt_ms": None
                    }
                if not is_same_subnet(src_ip, src_gw, src_mask):
                    return {
                        "success": False,
                        "status": "Destination Unreachable",
                        "error": f"Default gateway '{src_gw}' is outside the local subnet of node '{source_id}' ({src_ip}/{src_mask}).",
                        "rtt_ms": None
                    }

        path = self.find_active_path(source_id, target_id)
        if not path or len(path) < 1:
            return {
                "success": False,
                "status": "No Route to Host",
                "error": f"No active routing path between {source_id} and {target_id} (links severed or ports down).",
                "rtt_ms": None
            }

        accumulated_latency = 0.0
        ttl_remaining = 64 - len(path)

        for i in range(1, len(path)):
            hop = path[i]
            lid = hop["link_id"]
            link = self.links.get(lid, {})

            # Update interface packet & byte counters
            s_port = self.node_ports.get(path[i-1]["node_id"], {}).get(link.get("source_port_id", "eth0"))
            t_port = self.node_ports.get(hop["node_id"], {}).get(link.get("target_port_id", "eth0"))
            if s_port:
                s_port["tx_packets"] += 1
                s_port["tx_bytes"] += packet_size_bytes
            if t_port:
                t_port["rx_packets"] += 1
                t_port["rx_bytes"] += packet_size_bytes

            # Check if link drops packet due to packet loss %
            loss_rate = float(link.get("packet_loss_pct", 0.0))
            if loss_rate > 0.0 and random.uniform(0, 100) < loss_rate:
                if s_port:
                    s_port["tx_dropped"] += 1
                return {
                    "success": False,
                    "status": "Packet Dropped",
                    "error": f"Packet dropped on link {lid} ({loss_rate:.1f}% loss rate).",
                    "rtt_ms": None,
                    "failure_hop": hop["node_id"],
                    "hops": path
                }

            # Add hop latency + jitter
            base_lat = float(link.get("latency_ms", 2.0))
            jitter = float(link.get("jitter_ms", 0.5))
            hop_lat = max(0.2, base_lat + random.gauss(0, jitter))
            accumulated_latency += hop_lat

        rtt_ms = round((accumulated_latency * 2.0) + random.uniform(0.1, 0.4), 2)
        if rtt_ms > timeout_ms:
            return {"success": False, "status": "Request Timeout", "error": f"RTT ({rtt_ms}ms) exceeded timeout ({timeout_ms}ms).", "rtt_ms": rtt_ms}

        return {
            "success": True,
            "status": "Delivered",
            "rtt_ms": rtt_ms,
            "ttl": ttl_remaining,
            "hops": path,
            "error": None
        }

    def simulate_ping(
        self,
        source_id_or_ip: Optional[str] = None,
        target_id_or_ip: Optional[str] = None,
        packet_count: int = 4,
        packet_size_bytes: int = 64,
        timeout_ms: float = 1000.0
    ) -> Dict[str, Any]:
        """
        Executes a software-only ICMP Echo simulation between two virtual endpoints.
        Generates realistic statistical latency, jitter, loss %, and terminal output.
        """
        src = self.resolve_node_by_ip_or_id(source_id_or_ip) if source_id_or_ip else self.nodes.get("GW-CORE")
        tgt = self.resolve_node_by_ip_or_id(target_id_or_ip) if target_id_or_ip else self.nodes.get("RTU-DMA1")

        if not src:
            src = next(iter(self.nodes.values()))
        if not tgt:
            tgt = list(self.nodes.values())[-1]

        src_id = src["id"]
        src_ip = src.get("ip_address", "10.0.0.1")
        tgt_id = tgt["id"]
        tgt_ip = tgt.get("ip_address", "10.0.1.20")

        results = []
        rtt_values = []
        transmitted = packet_count
        received = 0

        term_lines = [
            f"PING {tgt_ip} ({tgt.get('name')}) from {src_ip} ({src.get('name')}): {packet_size_bytes} data bytes [SIMULATED]",
            "--- NETWATER VIRTUAL NETWORK SIMULATION ENGINE ---"
        ]

        sample_path = []
        for seq in range(1, packet_count + 1):
            pkt_res = self.route_packet(src_id, tgt_id, packet_size_bytes, timeout_ms)
            if pkt_res.get("hops"):
                sample_path = pkt_res["hops"]

            if pkt_res["success"]:
                received += 1
                rtt = pkt_res["rtt_ms"]
                ttl = pkt_res["ttl"]
                rtt_values.append(rtt)
                results.append({
                    "seq": seq,
                    "success": True,
                    "rtt_ms": rtt,
                    "ttl": ttl,
                    "error_message": None,
                    "hop_count": len(pkt_res.get("hops", []))
                })
                term_lines.append(f"{packet_size_bytes} bytes from {tgt_ip}: icmp_seq={seq} ttl={ttl} time={rtt:.2f} ms [SIMULATED]")
            else:
                err_msg = pkt_res.get("error") or pkt_res.get("status")
                results.append({
                    "seq": seq,
                    "success": False,
                    "rtt_ms": None,
                    "ttl": None,
                    "error_message": err_msg,
                    "hop_count": len(pkt_res.get("hops", []))
                })
                term_lines.append(f"Request timeout for icmp_seq {seq} ({err_msg}) [SIMULATED]")

        loss_pct = round(((transmitted - received) / transmitted) * 100.0, 1)

        min_rtt = min(rtt_values) if rtt_values else None
        max_rtt = max(rtt_values) if rtt_values else None
        avg_rtt = round(sum(rtt_values) / len(rtt_values), 2) if rtt_values else None
        if len(rtt_values) > 1 and avg_rtt is not None:
            variance = sum((x - avg_rtt) ** 2 for x in rtt_values) / len(rtt_values)
            stddev_rtt = round(math.sqrt(variance), 2)
        else:
            stddev_rtt = 0.0 if rtt_values else None

        term_lines.append(f"\n--- {tgt_ip} ping statistics [SIMULATED - SOFTWARE ONLY] ---")
        term_lines.append(f"{transmitted} packets transmitted, {received} received, {loss_pct}% packet loss")
        if avg_rtt is not None:
            term_lines.append(f"round-trip min/avg/max/stddev = {min_rtt:.2f}/{avg_rtt:.2f}/{max_rtt:.2f}/{stddev_rtt:.2f} ms")

        if loss_pct > 0:
            self.log_event(
                severity="warning" if loss_pct < 100 else "error",
                event_type="ping_failure",
                source_node_id=src_id,
                target_node_id=tgt_id,
                message=f"Simulated Ping from {src_id} ({src_ip}) to {tgt_id} ({tgt_ip}) resulted in {loss_pct}% packet loss.",
                message_uz=f"{src_id} dan {tgt_id} ga simulyatsiya pingi {loss_pct}% paket yo'qotilishiga olib keldi.",
                message_ru=f"Симуляция пинга от {src_id} до {tgt_id} показала потерю пакетов {loss_pct}%.",
                details={"loss_pct": loss_pct, "avg_rtt_ms": avg_rtt}
            )

        return {
            "source_node_id": src_id,
            "source_ip": src_ip,
            "target_node_id": tgt_id,
            "target_ip": tgt_ip,
            "packet_count": packet_count,
            "packets_transmitted": transmitted,
            "packets_received": received,
            "packet_loss_pct": loss_pct,
            "min_rtt_ms": min_rtt,
            "avg_rtt_ms": avg_rtt,
            "max_rtt_ms": max_rtt,
            "stddev_rtt_ms": stddev_rtt,
            "packets": results,
            "terminal_output": "\n".join(term_lines),
            "hops": sample_path,
            "is_simulated": True,
            "environment": "VIRTUAL_SOFTWARE_SIMULATION",
            "disclaimer": "VIRTUAL SIMULATION MODEL: Internal application packet model only. Not a live physical hardware measurement."
        }

    def simulate_traceroute(self, source_id_or_ip: Optional[str] = None, target_id_or_ip: Optional[str] = None, max_hops: int = 30) -> Dict[str, Any]:
        """
        Executes a software-only hop-by-hop traceroute between two endpoints.
        """
        src = self.resolve_node_by_ip_or_id(source_id_or_ip) if source_id_or_ip else self.nodes.get("GW-CORE")
        tgt = self.resolve_node_by_ip_or_id(target_id_or_ip) if target_id_or_ip else self.nodes.get("RTU-DMA1")

        if not src or not tgt:
            raise ValueError("Invalid source or target endpoint for traceroute.")

        src_id = src["id"]
        tgt_id = tgt["id"]
        src_ip = src.get("ip_address", "10.0.0.1")
        tgt_ip = tgt.get("ip_address", "10.0.1.20")

        path = self.find_active_path(src_id, tgt_id)
        hops_list = []
        term_lines = [
            f"traceroute to {tgt_ip} ({tgt.get('name')}), {max_hops} hops max, 60 byte packets [SIMULATED]",
            "--- NETWATER VIRTUAL NETWORK ROUTING ENGINE ---"
        ]

        if not path:
            term_lines.append(f" 1  * * * Destination Host Unreachable (Path severed or node offline)")
            return {
                "source_ip": src_ip,
                "target_ip": tgt_ip,
                "hops": [],
                "is_simulated": True,
                "terminal_output": "\n".join(term_lines),
                "disclaimer": "VIRTUAL SIMULATION MODEL: Hop-by-hop software routing trace."
            }

        cum_lat = 0.0
        for idx, step in enumerate(path[:max_hops]):
            hop_num = idx + 1
            node_id = step["node_id"]
            node = self.nodes.get(node_id, {})
            ip = node.get("ip_address", "0.0.0.0")
            cum_lat += step.get("hop_latency_ms", 1.0)
            probe_rtt = round(cum_lat * 2.0 + random.uniform(0.1, 0.4), 2)

            hop_item = {
                "hop_number": hop_num,
                "node_id": node_id,
                "node_name": node.get("name", node_id),
                "ip_address": ip,
                "interface": step.get("link_id") or "lo0",
                "rtt_ms": probe_rtt,
                "status": "responded"
            }
            hops_list.append(hop_item)
            term_lines.append(f" {hop_num:2d}  {node.get('name', node_id)} ({ip})  {probe_rtt:.2f} ms  {probe_rtt + 0.15:.2f} ms  {probe_rtt - 0.1:.2f} ms")

        return {
            "source_ip": src_ip,
            "target_ip": tgt_ip,
            "hops": hops_list,
            "is_simulated": True,
            "terminal_output": "\n".join(term_lines),
            "disclaimer": "VIRTUAL SIMULATION MODEL: Hop-by-hop software routing trace."
        }

    def get_failure_scenarios(self) -> List[Dict[str, Any]]:
        """Returns catalog of pre-configured connection failure scenarios."""
        return [
            {
                "id": "scenario_fiber_cut",
                "title": "Backbone Optical Fiber Severance",
                "title_uz": "Magistral optik kabel uzilishi",
                "title_ru": "Обрыв магистрального оптоволокна",
                "description": "Sever primary core link LINK-01 between Central SCADA Master Gateway and Substation 01. Forces rerouting or isolates DMA-1.",
                "description_uz": "Markaziy Gateway va 1-kichik stansiya orasidagi LINK-01 optik kabelini uzish. Trafikni zaxira halqaga majburlaydi.",
                "description_ru": "Разрыв основного оптоволоконного кабеля LINK-01 между главным шлюзом и подстанцией 01.",
                "severity": "critical",
                "icon": "fa-unlink"
            },
            {
                "id": "scenario_core_congestion",
                "title": "Severe Core Trunk Congestion & Packet Loss",
                "title_uz": "Magistral kanalida kuchli tirbandlik va paket yo'qotilishi",
                "title_ru": "Высокая загрузка и потеря пакетов на магистрали",
                "description": "Injects 35% packet loss and +150ms latency spike onto link LINK-02 serving the industrial sector.",
                "description_uz": "Sanoat sektoriga xizmat qiluvchi LINK-02 liniyasiga 35% paket yo'qotilishi va 150ms kechikish kiritish.",
                "description_ru": "Инъекция 35% потери пакетов и задержки 150мс на канале LINK-02 промзоны.",
                "severity": "warning",
                "icon": "fa-tachometer-alt"
            },
            {
                "id": "scenario_substation_reboot",
                "title": "Substation Router Warm Reboot Blackout",
                "title_uz": "Kichik stansiya yo'riqlagichini qayta yuklash",
                "title_ru": "Перезагрузка маршрутизатора подстанции",
                "description": "Triggers 8-second warm reboot on RTR-SUB01. Drops all active Modbus-TCP telemetry from Intake RTU and DMA-1.",
                "description_uz": "RTR-SUB01 yo'riqlagichini 8 soniyaga qayta yuklash. Intake RTU va DMA-1 telemetriyasini vaqtincha to'xtatadi.",
                "description_ru": "Перезагрузка RTR-SUB01 на 8 секунд. Все телеметрические пакеты RTU водозабора блокируются.",
                "severity": "warning",
                "icon": "fa-sync-alt"
            },
            {
                "id": "scenario_lorawan_jamming",
                "title": "LoRaWAN 868MHz Wireless RF Jamming",
                "title_uz": "LoRaWAN 868MGts radio chastota to'siqlari (Jamming)",
                "title_ru": "Радиопомехи и глушение LoRaWAN 868МГц",
                "description": "Inundates wireless mesh link LINK-07 with RF noise, raising packet loss to 75% and latency to 320ms.",
                "description_uz": "LINK-07 simsiz mesh liniyasiga radio to'siq berish: 75% paket yo'qotilishi va 320ms kechikish.",
                "description_ru": "Создание радиопомех на канале LINK-07: потеря пакетов 75% и задержка 320мс.",
                "severity": "error",
                "icon": "fa-broadcast-tower"
            },
            {
                "id": "scenario_port_flapping",
                "title": "Core Gateway Interface Port Flapping",
                "title_uz": "Markaziy shlyuz portining o'chirilishi (Port Down)",
                "title_ru": "Отключение порта на главном шлюзе",
                "description": "Administratively puts port eth1 on GW-CORE down, severing the northbound uplink.",
                "description_uz": "GW-CORE qurilmasidagi eth1 portini dasturiy ravishda o'chirib qo'yish (DOWN holat).",
                "description_ru": "Административное отключение порта eth1 на узле GW-CORE.",
                "severity": "warning",
                "icon": "fa-plug"
            },
            {
                "id": "scenario_heal_all",
                "title": "Emergency Auto-Mitigation & Network Healing",
                "title_uz": "Favqulodda avto-tiklash va tarmoqni davolash",
                "title_ru": "Автоматическое восстановление всех узлов и линий",
                "description": "Restores all links to healthy (0% loss, ~1.2ms latency), turns all device ports admin UP, and resets all reboot states.",
                "description_uz": "Barcha liniyalarni sog'lom holatga keltirish, barcha portlarni UP qilish va qurilmalarni faollashtirish.",
                "description_ru": "Восстановление всех каналов, включение всех портов и сброс сбоев.",
                "severity": "info",
                "icon": "fa-shield-alt"
            }
        ]

    def execute_scenario(self, scenario_id: str) -> Dict[str, Any]:
        """Executes a pre-defined connection failure scenario."""
        affected_nodes = []
        affected_links = []
        summary = ""

        if scenario_id == "scenario_fiber_cut":
            if "LINK-01" in self.links:
                self.set_link_status("LINK-01", "severed", packet_loss_pct=100.0)
                affected_links.append("LINK-01")
            summary = "Primary backbone fiber LINK-01 severed. Traffic forced to reroute via redundant backup link."

        elif scenario_id == "scenario_core_congestion":
            if "LINK-02" in self.links:
                self.set_link_status("LINK-02", "degraded", latency_ms=150.0, packet_loss_pct=35.0)
                affected_links.append("LINK-02")
            summary = "Severe congestion injected into LINK-02: 35% packet loss and 150ms latency."

        elif scenario_id == "scenario_substation_reboot":
            if "RTR-SUB01" in self.nodes:
                self.restart_device("RTR-SUB01", duration_seconds=8)
                affected_nodes.append("RTR-SUB01")
            summary = "Substation router RTR-SUB01 warm reboot triggered (8 seconds duration)."

        elif scenario_id == "scenario_lorawan_jamming":
            if "LINK-07" in self.links:
                self.set_link_status("LINK-07", "degraded", latency_ms=320.0, packet_loss_pct=75.0)
                affected_links.append("LINK-07")
            summary = "LoRaWAN 868MHz RF jamming applied to LINK-07 (75% loss, 320ms latency)."

        elif scenario_id == "scenario_port_flapping":
            if "GW-CORE" in self.nodes:
                self.toggle_port("GW-CORE", "eth1", admin_state="down")
                affected_nodes.append("GW-CORE")
                if "LINK-01" in self.links:
                    affected_links.append("LINK-01")
            summary = "Port eth1 on GW-CORE administratively set to DOWN."

        elif scenario_id == "scenario_heal_all":
            self.heal_all()
            affected_nodes = list(self.nodes.keys())
            affected_links = list(self.links.keys())
            summary = "All network links, ports, and nodes restored to full operational health."

        else:
            raise ValueError(f"Unknown scenario ID '{scenario_id}'.")

        self.log_event(
            severity="info" if scenario_id == "scenario_heal_all" else "warning",
            event_type="scenario_executed",
            message=f"Simulation scenario '{scenario_id}' executed. {summary}",
            message_uz=f"'{scenario_id}' simulyatsiya stsenariysi bajarildi: {summary}",
            message_ru=f"Сценарий симуляции '{scenario_id}' выполнен: {summary}",
            details={"scenario_id": scenario_id, "affected_links": affected_links, "affected_nodes": affected_nodes}
        )

        return {
            "scenario_id": scenario_id,
            "success": True,
            "affected_nodes": affected_nodes,
            "affected_links": affected_links,
            "summary": summary,
            "is_simulated": True
        }

    def heal_all(self):
        """Restores all links, ports, and nodes to optimal healthy states."""
        for link in self.links.values():
            link["status"] = "healthy"
            link["packet_loss_pct"] = 0.0
            base_lat = 1.2 if link["link_type"] == "fiber" else (5.0 if link["link_type"] == "ethernet" else 45.0)
            link["latency_ms"] = base_lat

        for nid, ports in self.node_ports.items():
            for port in ports.values():
                port["admin_state"] = "up"
                port["oper_state"] = "up"
                port["rx_dropped"] = 0
                port["tx_dropped"] = 0

        self.rebooting_devices.clear()

        for node in self.nodes.values():
            node["status"] = "online"

        self._recompute_reachability()
        self.log_event(
            severity="info",
            event_type="network_healed",
            message="Emergency healing completed. All links, ports, and nodes operational.",
            message_uz="Favqulodda tiklash yakunlandi. Barcha liniyalar va tugunlar ishchi holatda.",
            message_ru="Восстановление завершено. Все каналы и узлы переведены в рабочее состояние."
        )

    def log_event(
        self,
        severity: str,
        event_type: str,
        message: str,
        message_uz: Optional[str] = None,
        message_ru: Optional[str] = None,
        source_node_id: Optional[str] = None,
        target_node_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        """Logs a virtual network simulation event into the in-memory circular buffer."""
        evt = {
            "id": f"evt-{uuid.uuid4().hex[:8]}",
            "timestamp": utc_now_iso(),
            "severity": severity,
            "event_type": event_type,
            "source_node_id": source_node_id,
            "target_node_id": target_node_id,
            "message": message,
            "message_uz": message_uz or message,
            "message_ru": message_ru or message,
            "details": details or {},
            "is_simulated": True
        }
        self.event_log.appendleft(evt)

    def get_events(
        self,
        severity: Optional[str] = None,
        node_id: Optional[str] = None,
        event_type: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Returns filtered network simulation events."""
        evts = list(self.event_log)
        if severity:
            evts = [e for e in evts if e["severity"].lower() == severity.lower()]
        if node_id:
            evts = [e for e in evts if e["source_node_id"] == node_id or e["target_node_id"] == node_id]
        if event_type:
            evts = [e for e in evts if e["event_type"].lower() == event_type.lower()]
        if search:
            q = search.lower()
            evts = [e for e in evts if q in e["message"].lower() or (e.get("message_uz") and q in e["message_uz"].lower()) or (e.get("message_ru") and q in e["message_ru"].lower())]
        return evts[:limit]

    def set_link_status(self, link_id: str, status: str, latency_ms: Optional[float] = None, packet_loss_pct: Optional[float] = None):
        """Sets link condition (severed, degraded, healthy)."""
        if link_id not in self.links:
            raise ValueError(f"Link '{link_id}' not found.")

        link = self.links[link_id]
        link["status"] = status
        if latency_ms is not None:
            link["latency_ms"] = float(latency_ms)
        if packet_loss_pct is not None:
            link["packet_loss_pct"] = max(0.0, min(100.0, float(packet_loss_pct)))

        if status == "severed":
            link["packet_loss_pct"] = 100.0
            link["traffic_kbps"] = 0.0
        elif status == "healthy":
            if packet_loss_pct is None:
                link["packet_loss_pct"] = 0.0
            if latency_ms is None:
                link["latency_ms"] = 1.2 if link["link_type"] == "fiber" else (5.0 if link["link_type"] == "ethernet" else 45.0)

        # Refresh attached ports oper_state
        self._refresh_port_connections_for_node(link["source_node_id"])
        self._refresh_port_connections_for_node(link["target_node_id"])

        self._recompute_reachability()
        self.log_event(
            severity="warning" if status == "severed" else ("info" if status == "healthy" else "warning"),
            event_type="link_state_change",
            message=f"Link {link_id} condition changed to '{status}' (Loss: {link['packet_loss_pct']}%, Latency: {link['latency_ms']}ms).",
            message_uz=f"{link_id} aloqa liniyasi holati '{status}' ga o'zgartirildi (Yo'qotish: {link['packet_loss_pct']}%, Kechikish: {link['latency_ms']}ms).",
            message_ru=f"Состояние линии {link_id} изменено на '{status}' (Потеря: {link['packet_loss_pct']}%, Задержка: {link['latency_ms']}мс).",
            details={"link_id": link_id, "status": status, "latency_ms": link["latency_ms"], "packet_loss_pct": link["packet_loss_pct"]}
        )

    def _recompute_reachability(self):
        """
        Uses Breadth-First-Search (BFS) from the central SCADA Master Gateway
        to determine node reachability based on active, unsevered links and UP ports.
        """
        adj: Dict[str, List[str]] = {nid: [] for nid in self.nodes}
        for link in self.links.values():
            if link.get("status") != "severed" and link.get("packet_loss_pct", 0.0) < 95.0:
                s = link["source_node_id"]
                t = link["target_node_id"]
                if s in self.nodes and t in self.nodes:
                    s_port = self.node_ports.get(s, {}).get(link.get("source_port_id", "eth0"), {})
                    t_port = self.node_ports.get(t, {}).get(link.get("target_port_id", "eth0"), {})
                    if s_port.get("admin_state") != "down" and t_port.get("admin_state") != "down":
                        adj[s].append(t)
                        adj[t].append(s)

        visited: Set[str] = set()
        queue: List[str] = []
        if "GW-CORE" in self.nodes:
            queue.append("GW-CORE")
            visited.add("GW-CORE")
        else:
            roots = [nid for nid, n in self.nodes.items() if n.get("node_type") in ("gateway", "router")]
            if not roots and self.nodes:
                roots = [next(iter(self.nodes.keys()))]
            for r in roots:
                if r not in visited:
                    queue.append(r)
                    visited.add(r)

        while queue:
            curr = queue.pop(0)
            for neighbor in adj.get(curr, []):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        for nid, node in self.nodes.items():
            if nid in self.rebooting_devices:
                node["status"] = "rebooting"
            elif nid not in visited:
                node["status"] = "offline"
            else:
                is_degraded = False
                for link in self.links.values():
                    if link["status"] == "degraded" and (link["source_node_id"] == nid or link["target_node_id"] == nid):
                        is_degraded = True
                        break
                node["status"] = "degraded" if is_degraded else "online"

    def add_node(self, node: Dict[str, Any]):
        nid = node["id"]
        self.nodes[nid] = node
        self._init_node_ports(nid)
        self._recompute_reachability()

    def update_node(self, node_id: str, updates: Dict[str, Any]):
        if node_id in self.nodes:
            self.nodes[node_id].update(updates)
            self._recompute_reachability()

    def remove_node(self, node_id: str):
        if node_id in self.nodes:
            del self.nodes[node_id]
        if node_id in self.node_ports:
            del self.node_ports[node_id]
        if node_id in self.rebooting_devices:
            del self.rebooting_devices[node_id]

        links_to_remove = [lid for lid, l in self.links.items() if l["source_node_id"] == node_id or l["target_node_id"] == node_id]
        for lid in links_to_remove:
            del self.links[lid]
        self._recompute_reachability()

    def add_link(self, link: Dict[str, Any]):
        lid = link["id"]
        self.links[lid] = link
        self._refresh_port_connections_for_node(link["source_node_id"])
        self._refresh_port_connections_for_node(link["target_node_id"])
        self._recompute_reachability()

    def update_link(self, link_id: str, updates: Dict[str, Any]):
        if link_id in self.links:
            self.links[link_id].update(updates)
            link = self.links[link_id]
            self._refresh_port_connections_for_node(link["source_node_id"])
            self._refresh_port_connections_for_node(link["target_node_id"])
            self._recompute_reachability()

    def remove_link(self, link_id: str):
        if link_id in self.links:
            link = self.links[link_id]
            s = link["source_node_id"]
            t = link["target_node_id"]
            del self.links[link_id]
            self._refresh_port_connections_for_node(s)
            self._refresh_port_connections_for_node(t)
            self._recompute_reachability()

    def load_topology(self, nodes: List[Dict[str, Any]], links: List[Dict[str, Any]]):
        self.nodes = {n["id"]: dict(n) for n in nodes}
        self.links = {l["id"]: dict(l) for l in links}
        self.node_ports.clear()
        for nid in self.nodes:
            self._init_node_ports(nid)
        self._recompute_reachability()

    def step_simulation(self):
        """Discrete network telemetry tick with random jitter, traffic noise, and reboot expiration."""
        now = time.time()

        rebooted_to_clear = []
        for nid, finish_time in self.rebooting_devices.items():
            if now >= finish_time:
                rebooted_to_clear.append(nid)

        for nid in rebooted_to_clear:
            del self.rebooting_devices[nid]
            if nid in self.nodes:
                self.nodes[nid]["status"] = "online"
                self.nodes[nid]["cpu_load"] = round(random.uniform(15.0, 30.0), 1)
                self.log_event(
                    severity="info",
                    event_type="device_booted_online",
                    source_node_id=nid,
                    message=f"Device {nid} reboot complete. Operational and online.",
                    message_uz=f"{nid} qurilmasi qayta yuklandi va tarmoqqa qaytdi.",
                    message_ru=f"Устройство {nid} успешно перезагружено и вернулось в сеть."
                )

        for link in self.links.values():
            if link["status"] == "healthy":
                base_lat = 1.2 if link["link_type"] in ("fiber", "optical_fiber", "passive_optical_fiber") else (5.0 if link["link_type"] == "ethernet" else 45.0)
                link["latency_ms"] = round(max(0.5, base_lat + random.gauss(0, link.get("jitter_ms", 0.2))), 1)
                link["traffic_kbps"] = round(max(10.0, link.get("traffic_kbps", 50.0) + random.gauss(0, 5.0)), 1)
            elif link["status"] == "degraded":
                link["latency_ms"] = round(max(80.0, 180.0 + random.gauss(0, 30.0)), 1)
                link["packet_loss_pct"] = round(max(5.0, min(80.0, 25.0 + random.gauss(0, 5.0))), 1)

        for nid, node in self.nodes.items():
            if nid in self.rebooting_devices:
                node["cpu_load"] = round(random.uniform(90.0, 99.0), 1)
            elif node["status"] == "online":
                node["cpu_load"] = round(max(5.0, min(95.0, node.get("cpu_load", 15.0) + random.gauss(0, 1.5))), 1)
                node["memory_load"] = round(max(10.0, min(95.0, node.get("memory_load", 22.0) + random.gauss(0, 0.2))), 1)
            elif node["status"] == "offline":
                node["cpu_load"] = 0.0
                node["memory_load"] = 0.0

        self._recompute_reachability()

    def get_summary(self) -> Dict[str, Any]:
        """Calculates global network health score and statistics."""
        total_nodes = len(self.nodes)
        online_nodes = len([n for n in self.nodes.values() if n["status"] == "online"])
        degraded_nodes = len([n for n in self.nodes.values() if n["status"] == "degraded"])
        offline_nodes = len([n for n in self.nodes.values() if n["status"] in ("offline", "rebooting")])

        total_links = len(self.links)
        healthy_links = len([l for l in self.links.values() if l["status"] == "healthy"])
        severed_links = len([l for l in self.links.values() if l["status"] == "severed"])

        latencies = [l["latency_ms"] for l in self.links.values() if l["status"] != "severed"]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0.0

        losses = [l["packet_loss_pct"] for l in self.links.values()]
        avg_loss = sum(losses) / len(losses) if losses else 0.0

        health_score = max(0.0, min(100.0, (online_nodes / total_nodes * 60.0) + (healthy_links / total_links * 40.0) - (avg_loss * 0.5))) if total_nodes > 0 and total_links > 0 else 0.0

        return {
            "total_nodes": total_nodes,
            "online_nodes": online_nodes,
            "degraded_nodes": degraded_nodes,
            "offline_nodes": offline_nodes,
            "total_links": total_links,
            "healthy_links": healthy_links,
            "severed_links": severed_links,
            "average_latency_ms": round(avg_latency, 1),
            "average_packet_loss_pct": round(avg_loss, 1),
            "network_health_score": round(health_score, 1)
        }

    def get_all_nodes(self) -> List[Dict[str, Any]]:
        return list(self.nodes.values())

    def get_all_links(self) -> List[Dict[str, Any]]:
        return list(self.links.values())

    async def run_loop(self):
        self.is_running = True
        logger.info("Network Simulator loop started.")
        while self.is_running:
            try:
                self.step_simulation()
                await asyncio.sleep(self.tick_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in network simulator: {e}")
                await asyncio.sleep(1.0)
        self.is_running = False

    def start(self):
        if not self.is_running:
            self.is_running = True
            self._task = asyncio.create_task(self.run_loop())

    def stop(self):
        self.is_running = False
        if self._task and not self._task.done():
            self._task.cancel()

    # ------------------------------------------------------------------------
    # Subnet, VLAN & DHCP Simulation Integrations
    # ------------------------------------------------------------------------

    def calculate_subnet(self, ip_or_cidr: str, subnet_mask: Optional[Union[str, int]] = None) -> Dict[str, Any]:
        """Performs full mathematical IPv4 subnet analysis."""
        return calculate_subnet(ip_or_cidr, subnet_mask)

    def validate_ipv4(self, ip_str: str) -> Tuple[bool, Optional[str]]:
        """Validates an IPv4 address string."""
        return validate_ipv4(ip_str)

    def validate_gateway(self, gateway_ip: str, subnet_cidr: str) -> Tuple[bool, Optional[str]]:
        """Validates that a default gateway IP belongs to the subnet's usable host range."""
        return validate_gateway_for_subnet(gateway_ip, subnet_cidr)

    def divide_subnet(
        self,
        base_cidr: str,
        num_subnets: Optional[int] = None,
        host_requirements: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """Divides an IPv4 base block into subnets using equal division or VLSM."""
        return divide_subnet(base_cidr, num_subnets=num_subnets, host_requirements=host_requirements)

    def create_vlan(
        self,
        vlan_id: int,
        name: str,
        subnet_cidr: str,
        gateway_ip: str,
        description: Optional[str] = None,
        dhcp_enabled: bool = True,
        db: Optional[Any] = None
    ) -> Dict[str, Any]:
        """Creates a new virtual LAN in simulation and optional DB."""
        if not isinstance(vlan_id, int) or vlan_id < 1 or vlan_id > 4094:
            raise ValueError(f"VLAN ID {vlan_id} out of IEEE 802.1Q valid range (1 - 4094).")

        calculate_subnet(subnet_cidr)
        gw_valid, gw_err = validate_gateway_for_subnet(gateway_ip, subnet_cidr)
        if not gw_valid:
            raise ValueError(gw_err)

        if vlan_id in self.vlans:
            raise ValueError(f"VLAN {vlan_id} already exists in simulator.")

        vlan_record = {
            "id": f"vlan-{vlan_id}",
            "vlan_id": vlan_id,
            "name": name,
            "description": description,
            "subnet_cidr": subnet_cidr,
            "gateway_ip": gateway_ip,
            "dhcp_enabled": dhcp_enabled,
            "is_active": True,
            "is_simulated": True
        }
        self.vlans[vlan_id] = vlan_record

        if db:
            try:
                VlanDhcpService.create_vlan(
                    db=db,
                    vlan_id=vlan_id,
                    name=name,
                    subnet_cidr=subnet_cidr,
                    gateway_ip=gateway_ip,
                    description=description,
                    dhcp_enabled=dhcp_enabled
                )
            except Exception as e:
                logger.warning(f"DB synchronization for VLAN {vlan_id} skipped: {e}")

        self.log_event(
            severity="info",
            event_type="vlan_created",
            message=f"VLAN {vlan_id} ('{name}') created on subnet {subnet_cidr} (GW: {gateway_ip}).",
            message_uz=f"VLAN {vlan_id} ('{name}') yaratildi: {subnet_cidr}",
            message_ru=f"VLAN {vlan_id} ('{name}') создан в подсети {subnet_cidr}"
        )
        return vlan_record

    def delete_vlan(self, vlan_id: int, db: Optional[Any] = None) -> bool:
        """Deletes a simulated VLAN with protection for default VLAN 1."""
        if vlan_id == 1:
            raise ValueError("Default Management VLAN 1 cannot be deleted.")
        if vlan_id in self.vlans:
            del self.vlans[vlan_id]
        if db:
            try:
                VlanDhcpService.delete_vlan(db, vlan_id)
            except Exception:
                pass
        return True

    def get_vlans(self, db: Optional[Any] = None) -> List[Dict[str, Any]]:
        """Returns list of simulated VLANs."""
        return list(self.vlans.values())

    def assign_port_vlan(
        self,
        node_id: str,
        port_id: str,
        vlan_id: int,
        port_mode: str = "access",
        allowed_vlans: Optional[List[int]] = None
    ) -> Dict[str, Any]:
        """Assigns a virtual switch or node port to a VLAN."""
        if node_id not in self.nodes:
            raise ValueError(f"Node '{node_id}' does not exist.")
        if node_id not in self.node_ports:
            self._init_node_ports(node_id)

        ports = self.node_ports[node_id]
        if port_id not in ports:
            raise ValueError(f"Port '{port_id}' not found on node '{node_id}'.")

        if not isinstance(vlan_id, int) or vlan_id < 1 or vlan_id > 4094:
            raise ValueError(f"VLAN ID {vlan_id} is out of IEEE 802.1Q range (1 - 4094).")

        mode = port_mode.lower().strip()
        if mode not in ("access", "trunk"):
            raise ValueError(f"Port mode '{port_mode}' invalid. Must be 'access' or 'trunk'.")

        port = ports[port_id]
        port["vlan_id"] = vlan_id
        port["port_mode"] = mode
        port["allowed_vlans"] = allowed_vlans if (mode == "trunk" and allowed_vlans) else [vlan_id]

        self.log_event(
            severity="info",
            event_type="vlan_assigned",
            source_node_id=node_id,
            message=f"Port {port_id} on {node_id} assigned to VLAN {vlan_id} ({mode.upper()} mode).",
            message_uz=f"{node_id} dagi {port_id} porti VLAN {vlan_id} ga biriktirildi ({mode.upper()}).",
            message_ru=f"Порт {port_id} на {node_id} назначен в VLAN {vlan_id} (режим {mode.upper()})."
        )
        self._recompute_reachability()
        return port

    def get_port_vlan(self, node_id: str, port_id: str) -> Dict[str, Any]:
        """Returns VLAN details for a virtual port."""
        if node_id not in self.node_ports:
            self._init_node_ports(node_id)
        ports = self.node_ports.get(node_id, {})
        if port_id not in ports:
            raise ValueError(f"Port '{port_id}' not found on node '{node_id}'.")
        p = ports[port_id]
        return {
            "node_id": node_id,
            "port_id": port_id,
            "vlan_id": p.get("vlan_id", 1),
            "port_mode": p.get("port_mode", "access"),
            "allowed_vlans": p.get("allowed_vlans", [1])
        }

    def create_dhcp_pool(
        self,
        name: str,
        subnet_cidr: str,
        gateway_ip: str,
        range_start: str,
        range_end: str,
        vlan_id: Optional[int] = None,
        pool_id: Optional[str] = None,
        dns_servers: str = "10.0.0.1,1.1.1.1",
        lease_time_seconds: int = 86400,
        db: Optional[Any] = None
    ) -> Dict[str, Any]:
        """Creates a DHCP address pool in simulator and optional DB."""
        sub = calculate_subnet(subnet_cidr)
        gw_valid, gw_err = validate_gateway_for_subnet(gateway_ip, subnet_cidr)
        if not gw_valid:
            raise ValueError(gw_err)

        pid = pool_id or f"pool-{uuid.uuid4().hex[:8]}"
        pool_record = {
            "id": pid,
            "name": name,
            "vlan_id": vlan_id,
            "subnet_cidr": subnet_cidr,
            "gateway_ip": gateway_ip,
            "range_start": range_start,
            "range_end": range_end,
            "dns_servers": dns_servers,
            "lease_time_seconds": lease_time_seconds,
            "active_leases_count": 0,
            "is_simulated": True
        }
        self.dhcp_pools[pid] = pool_record

        if db:
            try:
                VlanDhcpService.create_dhcp_pool(
                    db=db,
                    name=name,
                    subnet_cidr=subnet_cidr,
                    gateway_ip=gateway_ip,
                    range_start=range_start,
                    range_end=range_end,
                    vlan_id=vlan_id,
                    dns_servers=dns_servers,
                    lease_time_seconds=lease_time_seconds
                )
            except Exception as e:
                logger.warning(f"DB synchronization for DHCP pool '{name}' skipped: {e}")

        return pool_record

    def request_dhcp_lease(
        self,
        pool_id: str,
        mac_address: str,
        client_hostname: Optional[str] = None,
        device_id: Optional[str] = None,
        db: Optional[Any] = None
    ) -> Dict[str, Any]:
        """Simulates DHCP lease acquisition and updates simulated device configuration."""
        if db:
            lease_data = VlanDhcpService.request_dhcp_lease(
                db=db,
                pool_id=pool_id,
                mac_address=mac_address,
                client_hostname=client_hostname,
                device_id=device_id
            )
        else:
            pool = self.dhcp_pools.get(pool_id)
            if not pool:
                raise ValueError(f"DHCP Pool '{pool_id}' not found.")
            sub = calculate_subnet(pool["subnet_cidr"])
            start_int = ip_to_int(pool["range_start"])
            end_int = ip_to_int(pool["range_end"])

            # Check existing lease
            existing = next((l for l in self.dhcp_leases.values() if l["pool_id"] == pool_id and l["mac_address"] == mac_address and l["status"] == "active"), None)
            if existing:
                existing["lease_end"] = datetime.now(timezone.utc) + timedelta(seconds=pool["lease_time_seconds"])
                lease_data = {
                    "lease_id": existing["id"],
                    "ip_address": existing["ip_address"],
                    "subnet_mask": sub["subnet_mask"],
                    "gateway_ip": pool["gateway_ip"],
                    "dns_servers": [s.strip() for s in pool["dns_servers"].split(",") if s.strip()],
                    "lease_seconds": pool["lease_time_seconds"],
                    "is_renewed": True,
                    "is_simulated": True
                }
            else:
                used_ips = {l["ip_address"] for l in self.dhcp_leases.values() if l["pool_id"] == pool_id and l["status"] == "active"}
                allocated_ip = None
                for cur_int in range(start_int, end_int + 1):
                    cand_ip = int_to_ip(cur_int)
                    if cand_ip not in used_ips and cand_ip != pool["gateway_ip"]:
                        allocated_ip = cand_ip
                        break
                if not allocated_ip:
                    raise ValueError(f"DHCP Address Pool '{pool['name']}' is completely exhausted ({len(used_ips)} addresses in use).")
                lid = f"lease-{uuid.uuid4().hex[:8]}"
                new_lease = {
                    "id": lid,
                    "pool_id": pool_id,
                    "ip_address": allocated_ip,
                    "mac_address": mac_address,
                    "client_hostname": client_hostname,
                    "device_id": device_id,
                    "lease_start": datetime.now(timezone.utc),
                    "lease_end": datetime.now(timezone.utc) + timedelta(seconds=pool["lease_time_seconds"]),
                    "status": "active"
                }
                self.dhcp_leases[lid] = new_lease
                lease_data = {
                    "lease_id": lid,
                    "ip_address": allocated_ip,
                    "subnet_mask": sub["subnet_mask"],
                    "gateway_ip": pool["gateway_ip"],
                    "dns_servers": [s.strip() for s in pool["dns_servers"].split(",") if s.strip()],
                    "lease_seconds": pool["lease_time_seconds"],
                    "is_renewed": False,
                    "is_simulated": True
                }

        # Automatically update device in simulator
        if device_id and device_id in self.nodes:
            self.set_node_ip_config(
                node_id=device_id,
                ip_address=lease_data["ip_address"],
                subnet_mask=lease_data["subnet_mask"],
                gateway_ip=lease_data["gateway_ip"],
                validate=False
            )

        self.log_event(
            severity="info",
            event_type="dhcp_lease_granted",
            source_node_id=device_id,
            message=f"DHCP Lease granted: IP {lease_data['ip_address']} assigned to {mac_address} (GW: {lease_data['gateway_ip']}).",
            message_uz=f"DHCP ijarasi berildi: {lease_data['ip_address']} ({mac_address})",
            message_ru=f"DHCP аренда выдана: {lease_data['ip_address']} ({mac_address})"
        )
        return lease_data

    def release_dhcp_lease(self, lease_id: str, db: Optional[Any] = None) -> bool:
        """Releases an active DHCP lease."""
        if lease_id in self.dhcp_leases:
            self.dhcp_leases[lease_id]["status"] = "released"
        if db:
            return VlanDhcpService.release_dhcp_lease(db, lease_id)
        return True

    # ========================================================================
    # Subscriber Access Network & Optical Network Integration
    # ========================================================================

    def sync_optical_devices_to_nodes(self, db: Optional[Any] = None) -> Dict[str, Any]:
        """
        Synchronizes database-backed OLTs and ONUs into the simulated network topology
        with virtual optical distribution links.
        """
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            from backend.app.models.subscriber_access import OpticalOlt, OpticalOnu
            olts = db.query(OpticalOlt).all()
            onus = db.query(OpticalOnu).all()
            olts_synced = 0
            onus_synced = 0

            for olt in olts:
                if olt.id not in self.nodes:
                    self.nodes[olt.id] = {
                        "id": olt.id,
                        "name": olt.name,
                        "node_type": "olt",
                        "ip_address": olt.management_ip,
                        "subnet_mask": "255.255.255.0",
                        "gateway_ip": "10.0.1.1",
                        "mac_address": olt.mac_address,
                        "protocol": "GPON-OLT",
                        "status": olt.status,
                        "cpu_load": 18.0,
                        "memory_load": 26.5,
                        "pos_x": 340,
                        "pos_y": 240,
                        "is_simulated": True
                    }
                    self._init_node_ports(olt.id)
                    olts_synced += 1

                # Ensure uplink to GW-CORE
                uplink_id = f"link-{olt.id}-core"
                if uplink_id not in self.links and "GW-CORE" in self.nodes:
                    self.links[uplink_id] = {
                        "id": uplink_id,
                        "source_node_id": "GW-CORE",
                        "target_node_id": olt.id,
                        "source_port_id": "eth1",
                        "target_port_id": "eth0",
                        "link_type": "optical_fiber",
                        "bandwidth_kbps": 10000000.0,
                        "status": "healthy" if olt.status == "online" else "severed",
                        "latency_ms": 1.2,
                        "packet_loss_pct": 0.0 if olt.status == "online" else 100.0,
                        "jitter_ms": 0.1,
                        "is_simulated": True
                    }

            for onu in onus:
                if onu.id not in self.nodes:
                    self.nodes[onu.id] = {
                        "id": onu.id,
                        "name": onu.name,
                        "node_type": "onu",
                        "ip_address": onu.ip_address or "10.0.2.100",
                        "subnet_mask": "255.255.255.0",
                        "gateway_ip": "10.0.2.1",
                        "mac_address": onu.mac_address or "52:54:00:88:00:00",
                        "protocol": "GPON-ODN",
                        "status": "online" if onu.status == "online" else "offline",
                        "rx_optical_power_dbm": onu.rx_optical_power_dbm,
                        "signal_health": onu.signal_health,
                        "cpu_load": 12.0,
                        "memory_load": 22.0,
                        "pos_x": 220,
                        "pos_y": 380,
                        "is_simulated": True
                    }
                    self._init_node_ports(onu.id)
                    onus_synced += 1

                # Link from OLT to ONU
                fiber_link_id = f"odn-{onu.olt_id}-{onu.id}"
                if fiber_link_id not in self.links and onu.olt_id in self.nodes:
                    self.links[fiber_link_id] = {
                        "id": fiber_link_id,
                        "source_node_id": onu.olt_id,
                        "target_node_id": onu.id,
                        "source_port_id": "eth1",
                        "target_port_id": "eth0",
                        "link_type": "passive_optical_fiber",
                        "bandwidth_kbps": 1244000.0,
                        "status": "healthy" if onu.status == "online" else "severed",
                        "distance_km": onu.fiber_distance_km,
                        "splitter_ratio": onu.splitter_ratio,
                        "rx_optical_power_dbm": onu.rx_optical_power_dbm,
                        "latency_ms": round(1.5 + (onu.fiber_distance_km or 1.0) * 0.005, 2),
                        "packet_loss_pct": 0.0 if onu.status == "online" else 100.0,
                        "jitter_ms": 0.2,
                        "is_simulated": True
                    }

            self._recompute_reachability()
            return {"olts_synced": olts_synced, "onus_synced": onus_synced, "is_simulated": True}
        finally:
            if close_db:
                db.close()

    def create_olt(
        self,
        name: str,
        management_ip: str,
        mac_address: str,
        db: Optional[Any] = None,
        **kwargs
    ) -> Any:
        """Creates a virtual OLT device and registers it into the network topology."""
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            olt = OpticalAccessService.create_olt(
                db=db,
                name=name,
                management_ip=management_ip,
                mac_address=mac_address,
                **kwargs
            )
            # Sync into in-memory topology
            self.nodes[olt.id] = {
                "id": olt.id,
                "name": olt.name,
                "node_type": "olt",
                "ip_address": olt.management_ip,
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.1.1",
                "mac_address": olt.mac_address,
                "protocol": "GPON-OLT",
                "status": "online",
                "cpu_load": 15.0,
                "memory_load": 22.0,
                "pos_x": 360,
                "pos_y": 240,
                "is_simulated": True
            }
            self._init_node_ports(olt.id)
            uplink_id = f"link-{olt.id}-core"
            if uplink_id not in self.links and "GW-CORE" in self.nodes:
                self.links[uplink_id] = {
                    "id": uplink_id,
                    "source_node_id": "GW-CORE",
                    "target_node_id": olt.id,
                    "source_port_id": "eth1",
                    "target_port_id": "eth0",
                    "link_type": "optical_fiber",
                    "bandwidth_kbps": 10000000.0,
                    "status": "healthy",
                    "latency_ms": 1.0,
                    "packet_loss_pct": 0.0,
                    "jitter_ms": 0.1,
                    "is_simulated": True
                }
            self._recompute_reachability()
            self.log_event(
                severity="info",
                event_type="olt_created",
                source_node_id=olt.id,
                message=f"Virtual GPON OLT '{olt.name}' registered (IP: {olt.management_ip}).",
                message_uz=f"Virtual GPON OLT '{olt.name}' ro'yxatdan o'tdi (IP: {olt.management_ip}).",
                message_ru=f"Виртуальный GPON OLT '{olt.name}' зарегистрирован (IP: {olt.management_ip})."
            )
            return olt
        finally:
            if close_db:
                db.close()

    def register_onu(
        self,
        olt_id: str,
        pon_port_id: str,
        serial_number: str,
        name: str,
        ip_address: str,
        mac_address: str,
        db: Optional[Any] = None,
        **kwargs
    ) -> Any:
        """Registers a virtual ONU device and establishes passive optical connection to OLT."""
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            onu = OpticalAccessService.register_onu(
                db=db,
                olt_id=olt_id,
                pon_port_id=pon_port_id,
                serial_number=serial_number,
                name=name,
                ip_address=ip_address,
                mac_address=mac_address,
                **kwargs
            )
            self.nodes[onu.id] = {
                "id": onu.id,
                "name": onu.name,
                "node_type": "onu",
                "ip_address": onu.ip_address,
                "subnet_mask": "255.255.255.0",
                "gateway_ip": "10.0.2.1",
                "mac_address": onu.mac_address,
                "protocol": "GPON-ODN",
                "status": "online" if onu.status == "online" else "offline",
                "rx_optical_power_dbm": onu.rx_optical_power_dbm,
                "signal_health": onu.signal_health,
                "cpu_load": 12.0,
                "memory_load": 22.0,
                "pos_x": 220,
                "pos_y": 380,
                "is_simulated": True
            }
            self._init_node_ports(onu.id)
            fiber_link_id = f"odn-{olt_id}-{onu.id}"
            self.links[fiber_link_id] = {
                "id": fiber_link_id,
                "source_node_id": olt_id,
                "target_node_id": onu.id,
                "source_port_id": "eth1",
                "target_port_id": "eth0",
                "link_type": "passive_optical_fiber",
                "bandwidth_kbps": 1244000.0,
                "status": "healthy" if onu.status == "online" else "severed",
                "distance_km": onu.fiber_distance_km,
                "splitter_ratio": onu.splitter_ratio,
                "rx_optical_power_dbm": onu.rx_optical_power_dbm,
                "latency_ms": round(1.5 + (onu.fiber_distance_km or 1.0) * 0.005, 2),
                "packet_loss_pct": 0.0 if onu.status == "online" else 100.0,
                "jitter_ms": 0.2,
                "is_simulated": True
            }
            self._recompute_reachability()
            self.log_event(
                severity="info",
                event_type="onu_registered",
                source_node_id=onu.id,
                message=f"Virtual ONU '{onu.name}' registered to OLT {olt_id} (Rx: {onu.rx_optical_power_dbm} dBm).",
                message_uz=f"Virtual ONU '{onu.name}' OLT {olt_id} ga ulandi (Rx: {onu.rx_optical_power_dbm} dBm).",
                message_ru=f"Виртуальный ONU '{onu.name}' подключен к OLT {olt_id} (Rx: {onu.rx_optical_power_dbm} dBm)."
            )
            return onu
        finally:
            if close_db:
                db.close()

    def configure_odn_relationship(
        self,
        onu_id: str,
        db: Optional[Any] = None,
        **kwargs
    ) -> Any:
        """Configures ODN fiber distance, splitter ratio, or attenuation and updates simulation state."""
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            onu_data = OpticalAccessService.configure_odn_relationship(db=db, onu_id=onu_id, **kwargs)
            target_id = onu_data.get("onu_id", onu_id)
            if target_id in self.nodes:
                is_online = onu_data.get("rx_optical_power_dbm", -45.0) > -32.0
                self.nodes[target_id]["status"] = "online" if is_online else "offline"
                self.nodes[target_id]["rx_optical_power_dbm"] = onu_data["rx_optical_power_dbm"]
                self.nodes[target_id]["signal_health"] = onu_data.get("signal_health", "optimal")

            for lid, link in self.links.items():
                if link["target_node_id"] == target_id:
                    is_online = onu_data.get("rx_optical_power_dbm", -45.0) > -32.0
                    link["status"] = "healthy" if is_online else "severed"
                    link["distance_km"] = onu_data["fiber_distance_km"]
                    link["splitter_ratio"] = onu_data["splitter_ratio"]
                    link["rx_optical_power_dbm"] = onu_data["rx_optical_power_dbm"]
                    link["packet_loss_pct"] = 0.0 if is_online else 100.0

            self._recompute_reachability()
            return onu_data
        finally:
            if close_db:
                db.close()

    def simulate_onu_disconnect(self, onu_id: str, reason: str = "fiber_cut", db: Optional[Any] = None) -> Dict[str, Any]:
        """Simulates ONU disconnection (e.g., fiber cut, dying gasp, LOS) in DB and network simulator."""
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            res = OpticalAccessService.simulate_disconnect(db=db, onu_id=onu_id, reason=reason)
            if onu_id in self.nodes:
                self.nodes[onu_id]["status"] = "offline"
                self.nodes[onu_id]["rx_optical_power_dbm"] = res.get("rx_optical_power_dbm", -45.0)

            for lid, link in self.links.items():
                if link["target_node_id"] == onu_id or link["source_node_id"] == onu_id:
                    link["status"] = "severed"
                    link["packet_loss_pct"] = 100.0

            self._recompute_reachability()
            self.log_event(
                severity="warning",
                event_type="onu_disconnected",
                source_node_id=onu_id,
                message=f"Simulated fault on ONU '{onu_id}': {res.get('message')}",
                message_uz=f"ONU '{onu_id}' bo'yicha simulyatsiya uzilishi: {res.get('message')}",
                message_ru=f"Имитация обрыва на ONU '{onu_id}': {res.get('message')}"
            )
            return res
        finally:
            if close_db:
                db.close()

    def simulate_onu_reconnect(self, onu_id: str, db: Optional[Any] = None) -> Dict[str, Any]:
        """Simulates ONU reconnection and optical link restoration in DB and network simulator."""
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            res = OpticalAccessService.simulate_reconnect(db=db, onu_id=onu_id)
            if onu_id in self.nodes:
                self.nodes[onu_id]["status"] = "online"
                self.nodes[onu_id]["rx_optical_power_dbm"] = res.get("rx_optical_power_dbm")

            for lid, link in self.links.items():
                if link["target_node_id"] == onu_id or link["source_node_id"] == onu_id:
                    link["status"] = "healthy"
                    link["packet_loss_pct"] = 0.0

            self._recompute_reachability()
            self.log_event(
                severity="info",
                event_type="onu_reconnected",
                source_node_id=onu_id,
                message=f"Simulated optical link restored for ONU '{onu_id}': {res.get('message')}",
                message_uz=f"ONU '{onu_id}' optik aloqasi qayta tiklandi: {res.get('message')}",
                message_ru=f"Оптическая связь для ONU '{onu_id}' восстановлена: {res.get('message')}"
            )
            return res
        finally:
            if close_db:
                db.close()

    def get_optical_summary(self, db: Optional[Any] = None) -> Dict[str, Any]:
        """Retrieves global optical access network statistics."""
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            return OpticalAccessService.get_summary(db=db)
        finally:
            if close_db:
                db.close()

    def get_optical_topology(self, db: Optional[Any] = None) -> Dict[str, Any]:
        """Retrieves optical access network hierarchical tree topology."""
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            return OpticalAccessService.get_topology_tree(db=db)
        finally:
            if close_db:
                db.close()

    def get_onu_statistics(self, onu_id: str, db: Optional[Any] = None) -> Dict[str, Any]:
        """Retrieves comprehensive operational statistics for an ONU."""
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            return OpticalAccessService.get_onu_statistics(db=db, onu_id=onu_id)
        finally:
            if close_db:
                db.close()

    def get_olt_statistics(self, olt_id: str, db: Optional[Any] = None) -> Dict[str, Any]:
        """Retrieves comprehensive operational statistics for an OLT."""
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            return OpticalAccessService.get_olt_statistics(db=db, olt_id=olt_id)
        finally:
            if close_db:
                db.close()


network_simulator = NetworkSimulator()
