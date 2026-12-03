from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class OpticalBudgetCalculationRequest(BaseModel):
    tx_power_dbm: float = Field(default=4.5, description="OLT Transceiver Tx optical power in dBm")
    distance_km: float = Field(default=2.5, ge=0.0, le=40.0, description="Fiber length in km")
    splitter_ratio: str = Field(default="1:32", description="Optical splitter ratio (1:2, 1:4, 1:8, 1:16, 1:32, 1:64)")
    added_attenuation_db: float = Field(default=0.0, ge=0.0, le=40.0, description="Extra fault attenuation (e.g. bend)")


class OpticalBudgetCalculationResponse(BaseModel):
    tx_power_dbm: float
    distance_km: float
    splitter_ratio: str
    splitter_loss_db: float
    fiber_run_loss_db: float
    connector_loss_db: float
    added_attenuation_db: float
    total_optical_loss_db: float
    rx_optical_power_dbm: float
    signal_health: str
    signal_health_label: str
    signal_health_color: str
    is_simulated: bool = True


# ============================================================================
# OLT & PON Port Schemas
# ============================================================================

class OltCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    model: Optional[str] = "Huawei SmartAX MA5800-X7"
    vendor: Optional[str] = "Huawei"
    management_ip: str
    mac_address: str
    location: Optional[str] = "Central SCADA Optical Distribution Hub"
    district: Optional[str] = "DMA-1 Central"
    total_pon_ports: int = Field(default=16, ge=1, le=64)
    uplink_bandwidth_gbps: float = Field(default=40.0, ge=1.0)


class OltUpdateRequest(BaseModel):
    name: Optional[str] = None
    management_ip: Optional[str] = None
    location: Optional[str] = None
    district: Optional[str] = None
    status: Optional[str] = None
    uplink_bandwidth_gbps: Optional[float] = None


class PonPortResponse(BaseModel):
    id: str
    olt_id: str
    port_number: str
    transceiver_class: str
    tx_optical_power_dbm: float
    rx_sensitivity_dbm: float
    max_split_ratio: int
    admin_state: str
    oper_state: str
    registered_onus_count: int = 0
    is_simulated: bool = True


class OltResponse(BaseModel):
    id: str
    name: str
    model: str
    vendor: str
    management_ip: str
    mac_address: str
    location: str
    district: str
    total_pon_ports: int
    status: str
    uplink_bandwidth_gbps: float
    pon_ports: List[PonPortResponse] = []
    is_simulated: bool = True
    created_at: datetime


class PonPortCreateRequest(BaseModel):
    port_number: str = Field(..., description="e.g. PON 1/5")
    transceiver_class: Optional[str] = "Class C+"
    tx_optical_power_dbm: Optional[float] = 4.5
    rx_sensitivity_dbm: Optional[float] = -32.0
    max_split_ratio: Optional[int] = 64


# ============================================================================
# ONU / ONT Schemas
# ============================================================================

class OnuCreateRequest(BaseModel):
    serial_number: str = Field(..., min_length=4, max_length=50)
    loid: Optional[str] = None
    name: str
    model: Optional[str] = "EchoLife EG8145V5 GPON ONT"
    vendor: Optional[str] = "Huawei"
    onu_type: Optional[str] = "ftth_residential"
    olt_id: str
    pon_port_id: str
    subscriber_id: Optional[str] = None
    building_id: Optional[str] = None
    apartment_id: Optional[int] = None
    fiber_distance_km: float = Field(default=2.5, ge=0.1, le=40.0)
    splitter_ratio: Optional[str] = "1:32"
    ip_address: Optional[str] = "10.0.2.100"
    mac_address: Optional[str] = "52:54:00:88:01:01"


class OnuUpdateRequest(BaseModel):
    name: Optional[str] = None
    model: Optional[str] = None
    onu_type: Optional[str] = None
    olt_id: Optional[str] = None
    pon_port_id: Optional[str] = None
    subscriber_id: Optional[str] = None
    building_id: Optional[str] = None
    apartment_id: Optional[int] = None
    fiber_distance_km: Optional[float] = None
    splitter_ratio: Optional[str] = None
    status: Optional[str] = None


class OnuResponse(BaseModel):
    id: str
    serial_number: str
    loid: Optional[str] = None
    name: str
    model: str
    vendor: str
    onu_type: str
    olt_id: Optional[str] = None
    pon_port_id: Optional[str] = None
    subscriber_id: Optional[str] = None
    subscriber_name: Optional[str] = None
    subscriber_account: Optional[str] = None
    building_id: Optional[str] = None
    building_name: Optional[str] = None
    apartment_id: Optional[int] = None
    fiber_distance_km: float
    splitter_ratio: str
    rx_optical_power_dbm: float
    tx_optical_power_dbm: float
    optical_loss_db: float
    added_attenuation_db: float
    status: str
    ip_address: str
    mac_address: str
    ethernet_ports_count: int = 4
    wifi_enabled: bool = True
    wifi_ssid: Optional[str] = None
    wifi_clients: int = 0
    is_simulated: bool = True
    last_status_change: datetime
    created_at: datetime


class OnuDetailResponse(OnuResponse):
    ethernet_ports: List[Dict[str, Any]] = []
    wifi_config: Dict[str, Any] = {}
    signal_health: str
    signal_health_label: str
    signal_health_color: str


class AssignSubscriberRequest(BaseModel):
    subscriber_id: str


# ============================================================================
# Simulation Actions & Summary Schemas
# ============================================================================

class DisconnectSimulationRequest(BaseModel):
    reason: str = Field(default="fiber_cut", description="fiber_cut, dying_gasp, offline")


class AttenuationSimulationRequest(BaseModel):
    added_attenuation_db: float = Field(default=6.0, ge=0.5, le=30.0)


class ConfigureOdnRelationshipRequest(BaseModel):
    pon_port_id: Optional[str] = None
    fiber_distance_km: Optional[float] = Field(None, ge=0.1, le=40.0)
    splitter_ratio: Optional[str] = None
    added_attenuation_db: Optional[float] = Field(None, ge=0.0, le=40.0)


class OnuStatisticsResponse(BaseModel):
    onu_id: str
    serial_number: str
    name: str
    status: str
    rx_optical_power_dbm: float
    tx_optical_power_dbm: float
    optical_loss_db: float
    fiber_distance_km: float
    splitter_ratio: str
    added_attenuation_db: float
    signal_health: str
    signal_health_label: str
    signal_health_color: str
    optical_margin_db: float
    rx_bytes: int
    tx_bytes: int
    rx_packets: int
    tx_packets: int
    rx_errors: int
    tx_errors: int
    ethernet_ports: List[Dict[str, Any]]
    wifi_stats: Dict[str, Any]
    is_simulated: bool = True
    disclaimer: str = "VIRTUAL ACCESS SIMULATION: All optical and packet values are simulated in-software."


class OltStatisticsResponse(BaseModel):
    olt_id: str
    name: str
    status: str
    total_pon_ports: int
    active_pon_ports: int
    registered_onus: int
    online_onus: int
    offline_onus: int
    total_capacity: int
    capacity_utilization_pct: float
    throughput_gbps: float
    rx_bytes: int
    tx_bytes: int
    is_simulated: bool = True
    disclaimer: str = "VIRTUAL ACCESS SIMULATION: All optical and packet values are simulated in-software."


class SimulationActionResult(BaseModel):
    onu_id: Optional[str] = None
    serial_number: Optional[str] = None
    status: Optional[str] = None
    rx_optical_power_dbm: Optional[float] = None
    added_attenuation_db: Optional[float] = None
    optical_loss_db: Optional[float] = None
    message: str
    is_simulated: bool = True


class OpticalSummaryResponse(BaseModel):
    total_olts: int
    online_olts: int
    total_pon_ports: int
    active_pon_ports: int
    total_onus: int
    online_onus: int
    offline_onus: int
    total_pon_capacity: int
    capacity_utilization_pct: float
    avg_rx_power_dbm: float
    avg_fiber_distance_km: float
    signal_distribution: Dict[str, int]
    is_simulated: bool = True
    disclaimer: str
