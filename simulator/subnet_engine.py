"""
NETWATER Simulator Subnet & IP Engine Module.
Provides IPv4 validation, subnet mask calculation, CIDR parsing,
host range derivation, VLSM division, VLAN management, and DHCP simulation.
"""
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
    SubnetEngine
)

__all__ = [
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
    "SubnetEngine"
]
