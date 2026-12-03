"""
NETWATER Simulator Architecture Module
Interfaces the Virtual Sensor Engine (VSE), Industrial OT Network Topology Simulator,
Professional IP & Subnet Calculation Engine, Subscriber Access Optical Network Engine,
and Virtual Water Sensor Engine (Virtual Smart Water Meters).
"""
from backend.app.services.sensor_engine import vse_engine, VirtualSensorEngine
from backend.app.services.network_engine import network_simulator, NetworkSimulator
from simulator.sensor_engine import (
    VirtualWaterMeter,
    VirtualWaterMeterEngine,
    virtual_meter_engine,
    get_diurnal_period,
    calculate_virtual_consumption,
    simulate_virtual_water_meter,
    create_virtual_meter,
    get_meter_engine
)
from simulator.subnet_engine import (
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
    SubnetEngine
)
from simulator.optical_engine import (
    calculate_optical_budget,
    SPLITTER_LOSS_MAP,
    DEFAULT_FIBER_LOSS_PER_KM,
    DEFAULT_CONNECTOR_LOSS_DB,
    OpticalAccessService,
    SubscriberAccessEngine,
    optical_service
)
from simulator.leak_detection import (
    WaterLeakAnomalyEngine,
    leak_detection_engine,
    DEFAULT_DETECTION_RULES
)

__all__ = [
    "vse_engine",
    "VirtualSensorEngine",
    "network_simulator",
    "NetworkSimulator",
    "VirtualWaterMeter",
    "VirtualWaterMeterEngine",
    "virtual_meter_engine",
    "get_diurnal_period",
    "calculate_virtual_consumption",
    "simulate_virtual_water_meter",
    "create_virtual_meter",
    "get_meter_engine",
    "validate_ipv4",
    "is_valid_ipv4",
    "validate_cidr_notation",
    "is_valid_cidr",
    "ip_to_int",
    "int_to_ip",
    "cidr_to_mask",
    "mask_to_cidr",
    "is_valid_netmask",
    "mask_to_wildcard",
    "to_binary_dotted",
    "classify_ipv4",
    "calculate_subnet",
    "is_ip_in_subnet",
    "is_ip_usable",
    "get_usable_host_range",
    "validate_gateway_for_subnet",
    "divide_subnet",
    "validate_mac_address",
    "VlanDhcpService",
    "subnet_service",
    "SubnetEngine",
    "calculate_optical_budget",
    "SPLITTER_LOSS_MAP",
    "DEFAULT_FIBER_LOSS_PER_KM",
    "DEFAULT_CONNECTOR_LOSS_DB",
    "OpticalAccessService",
    "SubscriberAccessEngine",
    "optical_service",
    "WaterLeakAnomalyEngine",
    "leak_detection_engine",
    "DEFAULT_DETECTION_RULES"
]
