from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict

class NetworkNodeBase(BaseModel):
    name: str
    name_uz: Optional[str] = None
    name_ru: Optional[str] = None
    node_type: str = Field(..., description="gateway, router, rtu, repeater, sensor_node")
    ip_address: str = "192.168.1.1"
    mac_address: str = "00:1A:2B:3C:4D:5E"
    protocol: str = "Modbus-TCP"
    status: str = "online"
    cpu_load: float = 12.0
    memory_load: float = 25.0
    pos_x: float = 100.0
    pos_y: float = 100.0
    device_id: Optional[str] = None

class NetworkNodeCreate(NetworkNodeBase):
    id: str

class NetworkNodeUpdate(BaseModel):
    name: Optional[str] = None
    name_uz: Optional[str] = None
    name_ru: Optional[str] = None
    status: Optional[str] = None
    cpu_load: Optional[float] = None
    memory_load: Optional[float] = None
    pos_x: Optional[float] = None
    pos_y: Optional[float] = None

class NetworkNodeOut(NetworkNodeBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    updated_at: datetime

class NetworkLinkBase(BaseModel):
    source_node_id: str
    target_node_id: str
    link_type: str = "ethernet"
    bandwidth_kbps: float = 10000.0
    latency_ms: float = 5.0
    jitter_ms: float = 1.0
    packet_loss_pct: float = 0.0
    traffic_kbps: float = 100.0
    status: str = "healthy"

class NetworkLinkCreate(NetworkLinkBase):
    id: str

class NetworkLinkUpdate(BaseModel):
    latency_ms: Optional[float] = None
    jitter_ms: Optional[float] = None
    packet_loss_pct: Optional[float] = None
    status: Optional[str] = None
    traffic_kbps: Optional[float] = None

class NetworkLinkOut(NetworkLinkBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    updated_at: datetime

class NetworkStatusSummary(BaseModel):
    total_nodes: int
    online_nodes: int
    degraded_nodes: int
    offline_nodes: int
    total_links: int
    healthy_links: int
    severed_links: int
    average_latency_ms: float
    average_packet_loss_pct: float
    network_health_score: float


# Interactive Topology Editor Request Schemas
class NodeCreateRequest(BaseModel):
    id: Optional[str] = None
    name: str
    node_type: str = Field(..., description="router, switch, server, pc, access_point, gateway, rtu")
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    pos_x: float = 200.0
    pos_y: float = 200.0
    status: str = "online"
    device_id: Optional[str] = None


class NodeUpdateRequest(BaseModel):
    name: Optional[str] = None
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    node_type: Optional[str] = None
    status: Optional[str] = None
    pos_x: Optional[float] = None
    pos_y: Optional[float] = None


class LinkCreateRequest(BaseModel):
    id: Optional[str] = None
    source_node_id: str
    target_node_id: str
    link_type: str = "ethernet"  # fiber, ethernet, wireless
    bandwidth_kbps: float = 10000.0
    latency_ms: float = 5.0
    packet_loss_pct: float = 0.0
    status: str = "healthy"  # healthy, degraded, severed


class LinkUpdateRequest(BaseModel):
    link_type: Optional[str] = None
    bandwidth_kbps: Optional[float] = None
    latency_ms: Optional[float] = None
    packet_loss_pct: Optional[float] = None
    status: Optional[str] = None


class NodePositionItem(BaseModel):
    id: str
    pos_x: float
    pos_y: float


class LayoutBatchUpdateRequest(BaseModel):
    positions: list[NodePositionItem]


class PresetCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    topology_data: Optional[dict] = None


# ============================================================================
# Software-Only Simulation Engine Schemas (Ping, Routing, Ports, Events)
# ============================================================================

class PingSimulationRequest(BaseModel):
    source_node_id: Optional[str] = None
    source_ip: Optional[str] = None
    target_node_id: Optional[str] = None
    target_ip: Optional[str] = None
    packet_count: int = Field(default=4, ge=1, le=20)
    packet_size_bytes: int = Field(default=64, ge=32, le=2048)
    timeout_ms: float = Field(default=1000.0, ge=100.0, le=10000.0)


class PingPacketResult(BaseModel):
    seq: int
    success: bool
    rtt_ms: Optional[float] = None
    ttl: Optional[int] = None
    error_message: Optional[str] = None
    hop_count: int = 0


class PingSimulationResponse(BaseModel):
    source_node_id: str
    source_ip: str
    target_node_id: Optional[str] = None
    target_ip: str
    packet_count: int
    packets_transmitted: int
    packets_received: int
    packet_loss_pct: float
    min_rtt_ms: Optional[float] = None
    avg_rtt_ms: Optional[float] = None
    max_rtt_ms: Optional[float] = None
    stddev_rtt_ms: Optional[float] = None
    packets: list[PingPacketResult]
    terminal_output: str
    hops: list[dict]
    is_simulated: bool = True
    environment: str = "VIRTUAL_SOFTWARE_SIMULATION"
    disclaimer: str = "VIRTUAL SIMULATION MODEL: Internal application packet model only. Not a live physical hardware measurement."


class TracerouteRequest(BaseModel):
    source_node_id: Optional[str] = None
    target_node_id: Optional[str] = None
    target_ip: Optional[str] = None
    max_hops: int = Field(default=30, ge=1, le=64)


class TracerouteHop(BaseModel):
    hop_number: int
    node_id: str
    node_name: str
    ip_address: str
    interface: Optional[str] = None
    rtt_ms: Optional[float] = None
    status: str = "responded"


class TracerouteResponse(BaseModel):
    source_ip: str
    target_ip: str
    hops: list[TracerouteHop]
    is_simulated: bool = True
    terminal_output: str
    disclaimer: str = "VIRTUAL SIMULATION MODEL: Hop-by-hop software routing trace."


class DeviceRestartRequest(BaseModel):
    node_id: str
    duration_seconds: int = Field(default=6, ge=2, le=60)


class DeviceRestartResponse(BaseModel):
    node_id: str
    status: str
    reboot_seconds: int
    message: str
    is_simulated: bool = True


class PortStatusItem(BaseModel):
    port_id: str
    name: str
    mac_address: str
    ip_address: Optional[str] = None
    subnet_mask: Optional[str] = "255.255.255.0"
    gateway: Optional[str] = None
    speed_mbps: float = 1000.0
    admin_state: str = "up"  # up, down
    oper_state: str = "up"   # up, down
    connected_link_id: Optional[str] = None
    connected_peer: Optional[str] = None
    rx_packets: int = 0
    tx_packets: int = 0
    rx_bytes: int = 0
    tx_bytes: int = 0
    rx_dropped: int = 0
    tx_dropped: int = 0
    is_simulated: bool = True


class PortStatusResponse(BaseModel):
    node_id: str
    node_name: str
    ports: list[PortStatusItem]
    is_simulated: bool = True


class PortToggleRequest(BaseModel):
    admin_state: Optional[str] = None  # "up", "down", or toggles if None


class IPConfigRequest(BaseModel):
    ip_address: Optional[str] = None
    subnet_mask: Optional[str] = None
    gateway_ip: Optional[str] = None


class ScenarioItem(BaseModel):
    id: str
    title: str
    title_uz: str
    title_ru: str
    description: str
    description_uz: str
    description_ru: str
    severity: str
    icon: str


class ScenarioExecuteRequest(BaseModel):
    scenario_id: str


class ScenarioExecuteResponse(BaseModel):
    scenario_id: str
    success: bool
    affected_nodes: list[str]
    affected_links: list[str]
    summary: str
    is_simulated: bool = True


class NetworkEventOut(BaseModel):
    id: str
    timestamp: datetime
    severity: str
    event_type: str
    source_node_id: Optional[str] = None
    target_node_id: Optional[str] = None
    message: str
    message_uz: Optional[str] = None
    message_ru: Optional[str] = None
    details: Optional[dict] = None
    is_simulated: bool = True


# ============================================================================
# IP & Subnet Calculation, VLAN, and DHCP Schemas
# ============================================================================

class SubnetCalculateRequest(BaseModel):
    ip_address: str
    prefix_or_mask: Optional[str] = "24"


class SubnetCalculateResponse(BaseModel):
    input_ip: str
    cidr_prefix: int
    cidr_notation: str
    subnet_mask: str
    wildcard_mask: str
    network_address: str
    broadcast_address: str
    first_usable_ip: str
    last_usable_ip: str
    usable_range: str
    total_addresses: int
    usable_hosts: int
    ip_binary: str
    mask_binary: str
    wildcard_binary: str
    classification: dict
    is_simulated: bool = True


class SubnetDivisionRequest(BaseModel):
    base_cidr: str
    num_subnets: Optional[int] = None
    host_requirements: Optional[list[dict]] = None


class GatewayValidationRequest(BaseModel):
    gateway_ip: str
    subnet_cidr: str


class GatewayValidationResponse(BaseModel):
    is_valid: bool
    gateway_ip: str
    subnet_cidr: str
    error_message: Optional[str] = None
    is_simulated: bool = True


class VlanCreateRequest(BaseModel):
    vlan_id: int = Field(..., ge=1, le=4094)
    name: str
    description: Optional[str] = None
    subnet_cidr: str
    gateway_ip: str
    dhcp_enabled: bool = True


class VlanUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    subnet_cidr: Optional[str] = None
    gateway_ip: Optional[str] = None
    dhcp_enabled: Optional[bool] = None
    is_active: Optional[bool] = None


class VlanResponse(BaseModel):
    id: str
    vlan_id: int
    name: str
    description: Optional[str] = None
    subnet_cidr: str
    gateway_ip: str
    dhcp_enabled: bool
    is_active: bool
    created_at: datetime
    is_simulated: bool = True


class PortVlanAssignRequest(BaseModel):
    node_id: str
    port_id: str
    vlan_id: int = Field(..., ge=1, le=4094)
    port_mode: str = Field(default="access", description="access, trunk")
    allowed_vlans: Optional[list[int]] = None


class PortVlanAssignResponse(BaseModel):
    node_id: str
    port_id: str
    vlan_id: int
    port_mode: str
    allowed_vlans: list[int]
    message: str
    is_simulated: bool = True


class DhcpPoolCreateRequest(BaseModel):
    name: str
    vlan_id: Optional[int] = None
    subnet_cidr: str
    gateway_ip: str
    range_start: str
    range_end: str
    dns_servers: Optional[str] = "10.0.0.1,1.1.1.1"
    lease_time_seconds: Optional[int] = 86400


class DhcpPoolResponse(BaseModel):
    id: str
    name: str
    vlan_id: Optional[int] = None
    subnet_cidr: str
    gateway_ip: str
    range_start: str
    range_end: str
    dns_servers: str
    lease_time_seconds: int
    active_leases_count: int = 0
    is_simulated: bool = True


class DhcpLeaseRequest(BaseModel):
    pool_id: str
    mac_address: str
    client_hostname: Optional[str] = None
    device_id: Optional[str] = None


class DhcpLeaseResponse(BaseModel):
    lease_id: str
    ip_address: str
    subnet_mask: str
    gateway_ip: str
    dns_servers: list[str]
    lease_seconds: int
    is_renewed: bool
    is_simulated: bool = True



