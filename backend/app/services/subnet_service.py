import math
import uuid
import re
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple, Union

from backend.app.database import SessionLocal
from backend.app.models.network import NetworkVlan, DhcpPool, DhcpLease, NetworkNode

logger = logging.getLogger("netwater.subnet")


def utc_now():
    return datetime.now(timezone.utc)


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


# ============================================================================
# Pure Mathematical IPv4 & Subnet Calculation Engine
# ============================================================================

def validate_ipv4(ip_str: Any) -> Tuple[bool, Optional[str]]:
    """
    Validates an IPv4 address string against RFC 791 / RFC 1122 specifications.
    Rejects:
    - Non-string or empty inputs
    - Incorrect octet counts (must be exactly 4)
    - Octets containing non-ASCII or non-digit characters (letters, symbols, negatives)
    - Octets with leading zeros (e.g. '01.02.03.04' is rejected to prevent octal ambiguity)
    - Octets out of range (0 to 255)
    - Extra whitespace or consecutive dots
    """
    if not isinstance(ip_str, str):
        return False, "IP address must be a string."

    stripped = ip_str.strip()
    if not stripped:
        return False, "IP address cannot be empty."

    # Prevent internal whitespace or tabs
    if any(c.isspace() for c in stripped):
        return False, "IP address cannot contain internal whitespace."

    parts = stripped.split(".")
    if len(parts) != 4:
        return False, f"IPv4 address must contain exactly 4 octets separated by dots (got {len(parts)})."

    for idx, p in enumerate(parts):
        if not p:
            return False, f"Octet {idx + 1} is empty."
        if not p.isascii() or not p.isdigit():
            return False, f"Octet {idx + 1} ('{p}') contains non-numeric characters."
        if len(p) > 1 and p.startswith("0"):
            return False, f"Octet {idx + 1} ('{p}') has invalid leading zeros."
        try:
            val = int(p)
        except ValueError:
            return False, f"Octet {idx + 1} ('{p}') is invalid."
        if val < 0 or val > 255:
            return False, f"Octet {idx + 1} value {val} is out of valid range (0 - 255)."

    return True, None


def is_valid_ipv4(ip_str: Any) -> bool:
    """Returns True if the string is a strictly valid IPv4 address."""
    valid, _ = validate_ipv4(ip_str)
    return valid


def validate_cidr_notation(cidr_str: Any) -> Tuple[bool, Optional[str], Optional[str], Optional[int]]:
    """
    Validates a CIDR notation string (e.g., '192.168.1.0/24').
    Returns (is_valid, error_message, ip_portion, prefix_length).
    """
    if not isinstance(cidr_str, str):
        return False, "CIDR notation must be a string.", None, None

    stripped = cidr_str.strip()
    if "/" not in stripped:
        return False, f"CIDR notation '{cidr_str}' missing '/' prefix separator.", None, None

    parts = stripped.split("/")
    if len(parts) != 2:
        return False, f"Invalid CIDR format '{cidr_str}'. Must be 'IP/prefix'.", None, None

    ip_part = parts[0].strip()
    prefix_part = parts[1].strip()

    valid_ip, ip_err = validate_ipv4(ip_part)
    if not valid_ip:
        return False, f"Invalid IP in CIDR: {ip_err}", None, None

    if not prefix_part.isdigit():
        return False, f"CIDR prefix '/{prefix_part}' is not an integer.", None, None

    prefix = int(prefix_part)
    if prefix < 0 or prefix > 32:
        return False, f"CIDR prefix '/{prefix}' out of valid range (0 - 32).", None, None

    return True, None, ip_part, prefix


def is_valid_cidr(cidr_str: Any) -> bool:
    """Returns True if the string is a valid CIDR notation."""
    valid, _, _, _ = validate_cidr_notation(cidr_str)
    return valid


def ip_to_int(ip_str: str) -> int:
    """Converts a validated IPv4 string into a 32-bit unsigned integer."""
    valid, err = validate_ipv4(ip_str)
    if not valid:
        raise ValueError(err)
    parts = [int(p) for p in ip_str.strip().split(".")]
    return (parts[0] << 24) | (parts[1] << 16) | (parts[2] << 8) | parts[3]


def int_to_ip(int_val: int) -> str:
    """Converts a 32-bit unsigned integer into a dotted-decimal IPv4 string."""
    if not isinstance(int_val, int) or int_val < 0 or int_val > 0xFFFFFFFF:
        raise ValueError(f"Integer {int_val} out of 32-bit unsigned range (0 - 4294967295).")
    return f"{(int_val >> 24) & 0xFF}.{(int_val >> 16) & 0xFF}.{(int_val >> 8) & 0xFF}.{int_val & 0xFF}"


def cidr_to_mask(prefix_len: int) -> str:
    """Converts a CIDR prefix length (0-32) to dotted-decimal subnet mask."""
    if not isinstance(prefix_len, int) or prefix_len < 0 or prefix_len > 32:
        raise ValueError(f"CIDR prefix length must be an integer between 0 and 32 (got {prefix_len}).")
    if prefix_len == 0:
        return "0.0.0.0"
    mask_int = ((0xFFFFFFFF << (32 - prefix_len)) & 0xFFFFFFFF)
    return int_to_ip(mask_int)


def mask_to_cidr(mask_str: str) -> int:
    """
    Converts a dotted-decimal subnet mask string to a CIDR prefix length.
    Validates that the netmask consists of contiguous 1-bits followed by 0-bits.
    Rejects non-contiguous masks like 255.255.254.1 or 255.0.255.0.
    """
    valid, err = validate_ipv4(mask_str)
    if not valid:
        raise ValueError(f"Invalid subnet mask: {err}")

    mask_int = ip_to_int(mask_str)
    if mask_int == 0:
        return 0

    bin_str = f"{mask_int:032b}"
    if "01" in bin_str:
        raise ValueError(f"Subnet mask '{mask_str}' is non-contiguous and invalid for IPv4 routing.")

    return bin_str.count("1")


def is_valid_netmask(mask_str: str) -> bool:
    """Returns True if the string is a contiguous valid IPv4 subnet mask."""
    try:
        mask_to_cidr(mask_str)
        return True
    except Exception:
        return False


def mask_to_wildcard(mask_str: str) -> str:
    """Calculates the wildcard (inverse) mask for ACL and OSPF configurations."""
    mask_int = ip_to_int(mask_str)
    wildcard_int = (~mask_int) & 0xFFFFFFFF
    return int_to_ip(wildcard_int)


def to_binary_dotted(int_val: int) -> str:
    """Converts a 32-bit integer into 4 dot-separated 8-bit binary octets."""
    if not isinstance(int_val, int) or int_val < 0 or int_val > 0xFFFFFFFF:
        raise ValueError(f"Integer {int_val} out of 32-bit unsigned range.")
    b0 = f"{(int_val >> 24) & 0xFF:08b}"
    b1 = f"{(int_val >> 16) & 0xFF:08b}"
    b2 = f"{(int_val >> 8) & 0xFF:08b}"
    b3 = f"{int_val & 0xFF:08b}"
    return f"{b0}.{b1}.{b2}.{b3}"


def classify_ipv4(ip_str: str) -> Dict[str, Any]:
    """
    Determines IPv4 address classification, RFC scopes, and classful heritage:
    - RFC 1918 Private (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16)
    - Loopback (127.0.0.0/8)
    - Link-Local APIPA (169.254.0.0/16)
    - Carrier Grade NAT (100.64.0.0/10)
    - Documentation (TEST-NET-1, TEST-NET-2, TEST-NET-3)
    - Multicast (224.0.0.0/4)
    - Limited Broadcast (255.255.255.255)
    - Default Route (0.0.0.0/0)
    - Public / Routable
    - Traditional Class: A, B, C, D, E
    """
    ip_int = ip_to_int(ip_str)
    first_octet = (ip_int >> 24) & 0xFF

    # Address Class
    if first_octet < 128:
        ip_class = "A"
    elif first_octet < 192:
        ip_class = "B"
    elif first_octet < 224:
        ip_class = "C"
    elif first_octet < 240:
        ip_class = "D (Multicast)"
    else:
        ip_class = "E (Experimental)"

    # Scope determination
    is_private = False
    scope = "Public Internet"

    # RFC 1918 10.0.0.0/8
    if (ip_int & 0xFF000000) == 0x0A000000:
        is_private = True
        scope = "RFC 1918 Private (10.0.0.0/8)"
    # RFC 1918 172.16.0.0/12
    elif (ip_int & 0xFFF00000) == 0xAC100000:
        is_private = True
        scope = "RFC 1918 Private (172.16.0.0/12)"
    # RFC 1918 192.168.0.0/16
    elif (ip_int & 0xFFFF0000) == 0xC0A80000:
        is_private = True
        scope = "RFC 1918 Private (192.168.0.0/16)"
    # Loopback 127.0.0.0/8
    elif (ip_int & 0xFF000000) == 0x7F000000:
        scope = "RFC 1122 Loopback (127.0.0.0/8)"
    # Link-local 169.254.0.0/16
    elif (ip_int & 0xFFFF0000) == 0xA9FE0000:
        scope = "RFC 3927 Link-Local (169.254.0.0/16)"
    # Carrier Grade NAT 100.64.0.0/10
    elif (ip_int & 0xFFC00000) == 0x64400000:
        scope = "RFC 6598 Shared Carrier NAT (100.64.0.0/10)"
    # RFC 5737 TEST-NET-1 (192.0.2.0/24)
    elif (ip_int & 0xFFFFFF00) == 0xC0000200:
        scope = "RFC 5737 TEST-NET-1 Documentation (192.0.2.0/24)"
    # RFC 5737 TEST-NET-2 (198.51.100.0/24)
    elif (ip_int & 0xFFFFFF00) == 0xC6336400:
        scope = "RFC 5737 TEST-NET-2 Documentation (198.51.100.0/24)"
    # RFC 5737 TEST-NET-3 (203.0.113.0/24)
    elif (ip_int & 0xFFFFFF00) == 0xCB007100:
        scope = "RFC 5737 TEST-NET-3 Documentation (203.0.113.0/24)"
    # RFC 2544 Benchmarking (198.18.0.0/15)
    elif (ip_int & 0xFFFE0000) == 0xC6120000:
        scope = "RFC 2544 Benchmark (198.18.0.0/15)"
    # Multicast 224.0.0.0/4
    elif (ip_int & 0xF0000000) == 0xE0000000:
        scope = "RFC 5771 Multicast (224.0.0.0/4)"
    # Broadcast
    elif ip_int == 0xFFFFFFFF:
        scope = "Limited Broadcast (255.255.255.255)"
    elif ip_int == 0x00000000:
        scope = "Default Unspecified Route (0.0.0.0/0)"

    return {
        "ip_class": ip_class,
        "is_private": is_private,
        "scope": scope
    }


def calculate_subnet(ip_or_cidr: str, subnet_mask: Optional[Union[str, int]] = None) -> Dict[str, Any]:
    """
    Performs full mathematical IPv4 subnet analysis.
    Supports:
    - CIDR notation string: '192.168.1.50/24'
    - IP address + subnet mask: '192.168.1.50', '255.255.255.0'
    - IP address + integer prefix: '192.168.1.50', 24
    - IP address + string prefix: '192.168.1.50', '/24'
    """
    if not isinstance(ip_or_cidr, str):
        raise ValueError("IP address or CIDR must be a string.")

    raw_ip = ip_or_cidr.strip()
    prefix = 24

    if "/" in raw_ip:
        parts = raw_ip.split("/")
        if len(parts) != 2:
            raise ValueError(f"Invalid CIDR notation '{raw_ip}'. Must be 'IP/prefix'.")
        ip_str = parts[0].strip()
        prefix_str = parts[1].strip()
        if not prefix_str.isdigit():
            raise ValueError(f"Invalid CIDR prefix length '/{prefix_str}'. Must be a number between 0 and 32.")
        prefix = int(prefix_str)
        if prefix < 0 or prefix > 32:
            raise ValueError(f"CIDR prefix '/{prefix}' out of range (0 to 32).")
        mask_str = cidr_to_mask(prefix)
    else:
        ip_str = raw_ip
        if subnet_mask is not None:
            if isinstance(subnet_mask, int):
                prefix = subnet_mask
                if prefix < 0 or prefix > 32:
                    raise ValueError(f"CIDR prefix length {prefix} out of range (0 to 32).")
                mask_str = cidr_to_mask(prefix)
            elif isinstance(subnet_mask, str):
                s_mask = subnet_mask.strip()
                if s_mask.startswith("/") and s_mask[1:].isdigit():
                    prefix = int(s_mask[1:])
                    if prefix < 0 or prefix > 32:
                        raise ValueError(f"CIDR prefix '/{prefix}' out of range (0 to 32).")
                    mask_str = cidr_to_mask(prefix)
                elif s_mask.isdigit():
                    prefix = int(s_mask)
                    if prefix < 0 or prefix > 32:
                        raise ValueError(f"CIDR prefix '/{prefix}' out of range (0 to 32).")
                    mask_str = cidr_to_mask(prefix)
                else:
                    prefix = mask_to_cidr(s_mask)
                    mask_str = s_mask
            else:
                raise ValueError("Subnet mask must be a dotted-decimal string or integer prefix.")
        else:
            prefix = 24
            mask_str = cidr_to_mask(prefix)

    valid_ip, ip_err = validate_ipv4(ip_str)
    if not valid_ip:
        raise ValueError(ip_err)

    ip_int = ip_to_int(ip_str)
    mask_int = ip_to_int(mask_str)
    wildcard_int = (~mask_int) & 0xFFFFFFFF
    network_int = ip_int & mask_int
    broadcast_int = network_int | wildcard_int

    network_address = int_to_ip(network_int)
    broadcast_address = int_to_ip(broadcast_int)
    wildcard_mask = int_to_ip(wildcard_int)

    total_addresses = 2 ** (32 - prefix)

    # Edge cases handling for host ranges:
    if prefix == 32:
        # Single Host Route (/32)
        usable_hosts = 1
        first_usable = ip_str
        last_usable = ip_str
        broadcast_display = "N/A (Host Route)"
    elif prefix == 31:
        # RFC 3021 Point-to-Point links (/31)
        usable_hosts = 2
        first_usable = network_address
        last_usable = broadcast_address
        broadcast_display = "N/A (RFC 3021 P2P)"
    elif prefix == 0:
        # Full IPv4 Space (/0)
        usable_hosts = 4294967294
        first_usable = "0.0.0.1"
        last_usable = "255.255.255.254"
        broadcast_display = broadcast_address
    else:
        usable_hosts = max(0, total_addresses - 2)
        first_usable = int_to_ip(network_int + 1)
        last_usable = int_to_ip(broadcast_int - 1)
        broadcast_display = broadcast_address

    classification = classify_ipv4(ip_str)

    return {
        "input_ip": ip_str,
        "cidr_prefix": prefix,
        "cidr_notation": f"{network_address}/{prefix}",
        "subnet_mask": mask_str,
        "wildcard_mask": wildcard_mask,
        "network_address": network_address,
        "broadcast_address": broadcast_display,
        "first_usable_ip": first_usable,
        "last_usable_ip": last_usable,
        "usable_range": f"{first_usable} - {last_usable}",
        "total_addresses": total_addresses,
        "usable_hosts": usable_hosts,
        "ip_binary": to_binary_dotted(ip_int),
        "mask_binary": to_binary_dotted(mask_int),
        "wildcard_binary": to_binary_dotted(wildcard_int),
        "classification": classification,
        "is_simulated": True
    }


def is_ip_in_subnet(ip_str: str, subnet_cidr: str) -> bool:
    """Returns True if the given IP address falls within the specified subnet boundary."""
    try:
        sub = calculate_subnet(subnet_cidr)
        ip_int = ip_to_int(ip_str)
        net_int = ip_to_int(sub["network_address"])
        mask_int = ip_to_int(sub["subnet_mask"])
        return (ip_int & mask_int) == net_int
    except Exception:
        return False


def is_ip_usable(ip_str: str, subnet_cidr: str) -> bool:
    """Returns True if the given IP address is within the usable host range of the subnet."""
    try:
        sub = calculate_subnet(subnet_cidr)
        prefix = sub["cidr_prefix"]
        ip_int = ip_to_int(ip_str)
        first_int = ip_to_int(sub["first_usable_ip"])
        last_int = ip_to_int(sub["last_usable_ip"])
        return first_int <= ip_int <= last_int
    except Exception:
        return False


def get_usable_host_range(subnet_cidr: str) -> Tuple[str, str]:
    """Returns a tuple of (first_usable_ip, last_usable_ip) for a subnet."""
    sub = calculate_subnet(subnet_cidr)
    return sub["first_usable_ip"], sub["last_usable_ip"]


def validate_gateway_for_subnet(gateway_ip: str, subnet_cidr: str) -> Tuple[bool, Optional[str]]:
    """
    Validates that a default gateway IP belongs to the subnet's usable host range.
    Rejects:
    - Gateway matching network address
    - Gateway matching broadcast address
    - Gateway outside subnet boundary
    """
    valid, err = validate_ipv4(gateway_ip)
    if not valid:
        return False, f"Invalid Gateway IP: {err}"

    try:
        sub = calculate_subnet(subnet_cidr)
    except Exception as e:
        return False, f"Invalid Subnet CIDR: {e}"

    prefix = sub["cidr_prefix"]
    gw_int = ip_to_int(gateway_ip)
    net_int = ip_to_int(sub["network_address"])

    if prefix == 32:
        if gateway_ip != sub["network_address"]:
            return False, f"On a /32 route, gateway must be {sub['network_address']}."
        return True, None

    if prefix == 31:
        # Both addresses usable on /31 (RFC 3021)
        if gw_int not in (net_int, net_int + 1):
            return False, f"Gateway {gateway_ip} is outside the /31 P2P subnet ({sub['network_address']} - {int_to_ip(net_int + 1)})."
        return True, None

    broad_int = net_int | ((~ip_to_int(sub["subnet_mask"])) & 0xFFFFFFFF)

    if gw_int == net_int:
        return False, f"Gateway IP {gateway_ip} cannot be the Subnet Network Address."
    if gw_int == broad_int:
        return False, f"Gateway IP {gateway_ip} cannot be the Subnet Broadcast Address."
    if gw_int < (net_int + 1) or gw_int > (broad_int - 1):
        return False, f"Gateway IP {gateway_ip} is outside the usable host range ({sub['first_usable_ip']} - {sub['last_usable_ip']})."

    return True, None


def divide_subnet(
    base_cidr: str,
    num_subnets: Optional[int] = None,
    host_requirements: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    Divides an IPv4 network block into subnets.
    Supports:
    1. Equal division: divide into N subnets (num_subnets = 2, 4, 8, 16...)
    2. Variable Length Subnet Masking (VLSM): allocate subnets sized to specific host counts.
    """
    base_info = calculate_subnet(base_cidr)
    base_net_int = ip_to_int(base_info["network_address"])
    base_prefix = base_info["cidr_prefix"]

    subnets_list = []

    if num_subnets is not None:
        if not isinstance(num_subnets, int) or num_subnets <= 0:
            raise ValueError(f"Requested number of subnets must be a positive integer (got {num_subnets}).")

        bits_needed = math.ceil(math.log2(num_subnets)) if num_subnets > 1 else 0
        new_prefix = base_prefix + bits_needed
        if new_prefix > 32:
            raise ValueError(f"Cannot divide /{base_prefix} into {num_subnets} subnets (new prefix /{new_prefix} exceeds /32 limit).")

        step = 2 ** (32 - new_prefix)
        for i in range(num_subnets):
            sub_net_int = base_net_int + (i * step)
            sub_net_ip = int_to_ip(sub_net_int)
            calc = calculate_subnet(f"{sub_net_ip}/{new_prefix}")
            calc["subnet_index"] = i + 1
            calc["subnet_name"] = f"Subnet-{i+1}"
            subnets_list.append(calc)

        return {
            "mode": "equal_division",
            "base_network": base_info["cidr_notation"],
            "requested_subnets": num_subnets,
            "new_prefix": new_prefix,
            "subnets": subnets_list,
            "is_simulated": True
        }

    elif host_requirements:
        if not isinstance(host_requirements, list) or len(host_requirements) == 0:
            raise ValueError("host_requirements must be a non-empty list of subnet requirement objects.")

        # VLSM: Sort requirements descending by required host count
        sorted_reqs = sorted(host_requirements, key=lambda x: x.get("hosts_needed", 0), reverse=True)
        current_offset = 0
        total_base_hosts = 2 ** (32 - base_prefix)

        for idx, req in enumerate(sorted_reqs):
            h_needed = int(req.get("hosts_needed", 2))
            if h_needed <= 0:
                raise ValueError(f"Subnet '{req.get('name', idx+1)}': hosts_needed must be a positive integer.")

            name = req.get("name") or f"Subnet-{idx+1}"

            # Host bits required: H + 2 (network + broadcast)
            needed_addrs = h_needed + 2
            host_bits = max(2, math.ceil(math.log2(needed_addrs)))
            sub_prefix = 32 - host_bits
            if sub_prefix < base_prefix:
                raise ValueError(f"Requirement for {h_needed} hosts requires /{sub_prefix}, which is larger than base network /{base_prefix}.")

            sub_size = 2 ** (32 - sub_prefix)

            # Check boundary alignment
            if current_offset % sub_size != 0:
                current_offset = ((current_offset // sub_size) + 1) * sub_size

            if current_offset + sub_size > total_base_hosts:
                raise ValueError(f"Address space in /{base_prefix} exhausted while allocating '{name}' ({h_needed} hosts needed, /{sub_prefix}).")

            sub_net_int = base_net_int + current_offset
            sub_net_ip = int_to_ip(sub_net_int)
            calc = calculate_subnet(f"{sub_net_ip}/{sub_prefix}")
            calc["subnet_index"] = idx + 1
            calc["subnet_name"] = name
            calc["hosts_requested"] = h_needed
            subnets_list.append(calc)

            current_offset += sub_size

        return {
            "mode": "vlsm",
            "base_network": base_info["cidr_notation"],
            "allocated_subnets_count": len(subnets_list),
            "unallocated_addresses": total_base_hosts - current_offset,
            "subnets": subnets_list,
            "is_simulated": True
        }

    else:
        raise ValueError("Either 'num_subnets' or 'host_requirements' must be provided for subnet division.")


def validate_mac_address(mac_str: str) -> Tuple[bool, Optional[str]]:
    """
    Validates an IEEE 802 MAC-48 address string.
    Accepts:
    - Colon-delimited: '52:54:00:12:34:56'
    - Hyphen-delimited: '52-54-00-12-34-56'
    - Dot-delimited Cisco style: '5254.0012.3456'
    """
    if not isinstance(mac_str, str):
        return False, "MAC address must be a string."
    stripped = mac_str.strip()
    if not stripped:
        return False, "MAC address cannot be empty."

    # Colon or hyphen format
    if ":" in stripped or "-" in stripped:
        sep = ":" if ":" in stripped else "-"
        parts = stripped.split(sep)
        if len(parts) != 6:
            return False, f"MAC address must contain 6 octets (got {len(parts)})."
        for p in parts:
            if len(p) != 2 or not all(c in "0123456789abcdefABCDEF" for c in p):
                return False, f"Invalid MAC hex octet '{p}'."
        return True, None

    # Cisco dot format (e.g. 5254.0012.3456)
    if "." in stripped:
        parts = stripped.split(".")
        if len(parts) != 3:
            return False, f"Cisco MAC address format must have 3 groups of 4 hex digits (got {len(parts)})."
        for p in parts:
            if len(p) != 4 or not all(c in "0123456789abcdefABCDEF" for c in p):
                return False, f"Invalid Cisco MAC group '{p}'."
        return True, None

    return False, "Unrecognized MAC address format. Use 'XX:XX:XX:XX:XX:XX' or 'XXXX.XXXX.XXXX'."


# ============================================================================
# Virtual VLAN & DHCP Services Manager
# ============================================================================

class VlanDhcpService:
    """
    Manages IEEE 802.1Q Virtual LANs, Switch Port assignments,
    and Dynamic Host Configuration Protocol (DHCP) address lease pools.
    """

    @staticmethod
    def ensure_default_vlans_and_pools(db):
        """Seeds canonical SCADA OT VLANs and DHCP pools if tables are empty."""
        count_vlan = db.query(NetworkVlan).count()
        if count_vlan == 0:
            vlans = [
                NetworkVlan(
                    id="vlan-1",
                    vlan_id=1,
                    name="Default Management LAN",
                    description="Default unsegmented OT management and switch coordination",
                    subnet_cidr="10.0.0.0/24",
                    gateway_ip="10.0.0.1",
                    dhcp_enabled=True,
                    is_active=True
                ),
                NetworkVlan(
                    id="vlan-10",
                    vlan_id=10,
                    name="SCADA Core OT Primary",
                    description="High-security SCADA master servers, historians, and primary core routers",
                    subnet_cidr="10.0.1.0/24",
                    gateway_ip="10.0.1.1",
                    dhcp_enabled=False,  # Static addressing for core PLCs
                    is_active=True
                ),
                NetworkVlan(
                    id="vlan-20",
                    vlan_id=20,
                    name="Smart Water Metering (IoT)",
                    description="LoRaWAN and cellular Smart Water Meters telemetry ingest",
                    subnet_cidr="10.0.2.0/24",
                    gateway_ip="10.0.2.1",
                    dhcp_enabled=True,
                    is_active=True
                ),
                NetworkVlan(
                    id="vlan-30",
                    vlan_id=30,
                    name="District Metered Areas (DMA)",
                    description="DMA flowmeters, pressure boosting pumps, and valve actuators",
                    subnet_cidr="10.0.3.0/24",
                    gateway_ip="10.0.3.1",
                    dhcp_enabled=True,
                    is_active=True
                ),
                NetworkVlan(
                    id="vlan-40",
                    vlan_id=40,
                    name="Dispatcher Workstations",
                    description="Central control room dispatcher PCs and engineering workstations",
                    subnet_cidr="10.0.4.0/24",
                    gateway_ip="10.0.4.1",
                    dhcp_enabled=True,
                    is_active=True
                )
            ]
            db.add_all(vlans)
            db.commit()

        count_dhcp = db.query(DhcpPool).count()
        if count_dhcp == 0:
            pools = [
                DhcpPool(
                    id="pool-smart-meters",
                    vlan_id=20,
                    name="Smart Water Meters Dynamic Pool",
                    subnet_cidr="10.0.2.0/24",
                    gateway_ip="10.0.2.1",
                    range_start="10.0.2.50",
                    range_end="10.0.2.200",
                    dns_servers="10.0.0.1,1.1.1.1",
                    lease_time_seconds=86400
                ),
                DhcpPool(
                    id="pool-dispatch-pcs",
                    vlan_id=40,
                    name="Dispatcher Workstations Dynamic Pool",
                    subnet_cidr="10.0.4.0/24",
                    gateway_ip="10.0.4.1",
                    range_start="10.0.4.10",
                    range_end="10.0.4.100",
                    dns_servers="10.0.0.1,8.8.8.8",
                    lease_time_seconds=28800
                )
            ]
            db.add_all(pools)
            db.commit()

    @staticmethod
    def create_vlan(
        db,
        vlan_id: int,
        name: str,
        subnet_cidr: str,
        gateway_ip: str,
        description: Optional[str] = None,
        dhcp_enabled: bool = True,
        is_active: bool = True
    ) -> NetworkVlan:
        """
        Creates and validates a new IEEE 802.1Q VLAN.
        Enforces:
        - 1 <= vlan_id <= 4094 (VLAN 0 and 4095 reserved by IEEE 802.1Q)
        - Subnet CIDR mathematical validity
        - Gateway IP belonging to usable host range
        - Unique VLAN ID
        """
        if not isinstance(vlan_id, int) or vlan_id < 1 or vlan_id > 4094:
            raise ValueError(f"VLAN ID {vlan_id} is out of IEEE 802.1Q valid range (1 - 4094).")

        # Validate CIDR
        calculate_subnet(subnet_cidr)

        # Validate Gateway
        gw_valid, gw_err = validate_gateway_for_subnet(gateway_ip, subnet_cidr)
        if not gw_valid:
            raise ValueError(gw_err)

        existing = db.query(NetworkVlan).filter(NetworkVlan.vlan_id == vlan_id).first()
        if existing:
            raise ValueError(f"VLAN {vlan_id} already exists ('{existing.name}').")

        new_vlan = NetworkVlan(
            id=f"vlan-{vlan_id}",
            vlan_id=vlan_id,
            name=name.strip(),
            description=description.strip() if description else None,
            subnet_cidr=subnet_cidr.strip(),
            gateway_ip=gateway_ip.strip(),
            dhcp_enabled=dhcp_enabled,
            is_active=is_active
        )
        db.add(new_vlan)
        db.commit()
        db.refresh(new_vlan)
        return new_vlan

    @staticmethod
    def delete_vlan(db, vlan_id: int) -> bool:
        """Deletes a VLAN with protection for default VLAN 1."""
        if vlan_id == 1:
            raise ValueError("Default Management VLAN 1 cannot be deleted.")

        vlan = db.query(NetworkVlan).filter(NetworkVlan.vlan_id == vlan_id).first()
        if not vlan:
            return False

        db.delete(vlan)
        db.commit()
        return True

    @staticmethod
    def create_dhcp_pool(
        db,
        name: str,
        subnet_cidr: str,
        gateway_ip: str,
        range_start: str,
        range_end: str,
        vlan_id: Optional[int] = None,
        dns_servers: str = "10.0.0.1,1.1.1.1",
        lease_time_seconds: int = 86400
    ) -> DhcpPool:
        """
        Creates and validates a new DHCP IP Address Pool.
        Validates:
        - Subnet CIDR and Gateway IP
        - range_start and range_end within usable host range of subnet
        - range_start <= range_end
        - Gateway IP collision with lease pool
        """
        sub = calculate_subnet(subnet_cidr)
        gw_valid, gw_err = validate_gateway_for_subnet(gateway_ip, subnet_cidr)
        if not gw_valid:
            raise ValueError(gw_err)

        start_valid, start_err = validate_ipv4(range_start)
        if not start_valid:
            raise ValueError(f"Invalid range_start: {start_err}")

        end_valid, end_err = validate_ipv4(range_end)
        if not end_valid:
            raise ValueError(f"Invalid range_end: {end_err}")

        s_int = ip_to_int(range_start)
        e_int = ip_to_int(range_end)
        gw_int = ip_to_int(gateway_ip)
        first_int = ip_to_int(sub["first_usable_ip"])
        last_int = ip_to_int(sub["last_usable_ip"])

        if s_int < first_int or s_int > last_int:
            raise ValueError(f"range_start {range_start} is outside usable range ({sub['first_usable_ip']} - {sub['last_usable_ip']}).")
        if e_int < first_int or e_int > last_int:
            raise ValueError(f"range_end {range_end} is outside usable range ({sub['first_usable_ip']} - {sub['last_usable_ip']}).")
        if s_int > e_int:
            raise ValueError(f"range_start ({range_start}) cannot be greater than range_end ({range_end}).")
        if s_int <= gw_int <= e_int:
            logger.warning(f"DHCP pool '{name}' range includes gateway IP {gateway_ip}; gateway will be excluded from dynamic allocation.")

        new_pool = DhcpPool(
            id=f"pool-{uuid.uuid4().hex[:8]}",
            name=name.strip(),
            vlan_id=vlan_id,
            subnet_cidr=subnet_cidr.strip(),
            gateway_ip=gateway_ip.strip(),
            range_start=range_start.strip(),
            range_end=range_end.strip(),
            dns_servers=dns_servers.strip(),
            lease_time_seconds=lease_time_seconds or 86400
        )
        db.add(new_pool)
        db.commit()
        db.refresh(new_pool)
        return new_pool

    @staticmethod
    def request_dhcp_lease(
        db,
        pool_id: str,
        mac_address: str,
        client_hostname: Optional[str] = None,
        device_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Simulates dynamic IP lease allocation from a DHCP address pool (DORA cycle).
        Validates MAC address, checks for existing active lease to renew,
        allocates lowest unassigned IP in pool, and excludes gateway IP.
        """
        mac_valid, mac_err = validate_mac_address(mac_address)
        if not mac_valid:
            raise ValueError(f"Invalid client MAC address: {mac_err}")

        pool = db.query(DhcpPool).filter(DhcpPool.id == pool_id).first()
        if not pool:
            raise ValueError(f"DHCP Pool '{pool_id}' not found.")

        # Check existing active lease for this MAC
        existing = db.query(DhcpLease).filter(
            DhcpLease.pool_id == pool.id,
            DhcpLease.mac_address == mac_address,
            DhcpLease.status == "active"
        ).first()

        sub = calculate_subnet(pool.subnet_cidr)
        start_int = ip_to_int(pool.range_start)
        end_int = ip_to_int(pool.range_end)

        if existing:
            # Renew lease
            existing.lease_end = utc_now() + timedelta(seconds=pool.lease_time_seconds)
            existing.client_hostname = client_hostname or existing.client_hostname
            db.commit()
            return {
                "lease_id": existing.id,
                "ip_address": existing.ip_address,
                "subnet_mask": sub["subnet_mask"],
                "gateway_ip": pool.gateway_ip,
                "dns_servers": [s.strip() for s in pool.dns_servers.split(",") if s.strip()],
                "lease_seconds": pool.lease_time_seconds,
                "is_renewed": True,
                "is_simulated": True
            }

        # Find all currently active leased IPs in this pool
        active_leases = db.query(DhcpLease).filter(
            DhcpLease.pool_id == pool.id,
            DhcpLease.status == "active"
        ).all()
        used_ips = {l.ip_address for l in active_leases}

        allocated_ip = None
        for cur_int in range(start_int, end_int + 1):
            cand_ip = int_to_ip(cur_int)
            if cand_ip not in used_ips and cand_ip != pool.gateway_ip:
                allocated_ip = cand_ip
                break

        if not allocated_ip:
            raise ValueError(f"DHCP Address Pool '{pool.name}' is completely exhausted ({len(used_ips)} addresses in use).")

        new_lease = DhcpLease(
            id=f"lease-{uuid.uuid4().hex[:8]}",
            pool_id=pool.id,
            ip_address=allocated_ip,
            mac_address=mac_address,
            client_hostname=client_hostname or f"DHCP-Client-{allocated_ip.split('.')[-1]}",
            device_id=device_id,
            lease_start=utc_now(),
            lease_end=utc_now() + timedelta(seconds=pool.lease_time_seconds),
            status="active"
        )
        db.add(new_lease)
        db.commit()

        return {
            "lease_id": new_lease.id,
            "ip_address": allocated_ip,
            "subnet_mask": sub["subnet_mask"],
            "gateway_ip": pool.gateway_ip,
            "dns_servers": [s.strip() for s in pool.dns_servers.split(",") if s.strip()],
            "lease_seconds": pool.lease_time_seconds,
            "is_renewed": False,
            "is_simulated": True
        }

    @staticmethod
    def release_dhcp_lease(db, lease_id: str) -> bool:
        """Releases an active DHCP lease back to the pool."""
        lease = db.query(DhcpLease).filter(DhcpLease.id == lease_id).first()
        if not lease:
            return False
        lease.status = "released"
        db.commit()
        return True


# Unified SubnetEngine class bundling all pure functions and methods
class SubnetEngine:
    """Unified professional IP and Subnet Calculation Engine."""
    validate_ipv4 = staticmethod(validate_ipv4)
    is_valid_ipv4 = staticmethod(is_valid_ipv4)
    validate_cidr_notation = staticmethod(validate_cidr_notation)
    is_valid_cidr = staticmethod(is_valid_cidr)
    ip_to_int = staticmethod(ip_to_int)
    int_to_ip = staticmethod(int_to_ip)
    cidr_to_mask = staticmethod(cidr_to_mask)
    mask_to_cidr = staticmethod(mask_to_cidr)
    is_valid_netmask = staticmethod(is_valid_netmask)
    mask_to_wildcard = staticmethod(mask_to_wildcard)
    to_binary_dotted = staticmethod(to_binary_dotted)
    classify_ipv4 = staticmethod(classify_ipv4)
    calculate_subnet = staticmethod(calculate_subnet)
    is_ip_in_subnet = staticmethod(is_ip_in_subnet)
    is_ip_usable = staticmethod(is_ip_usable)
    get_usable_host_range = staticmethod(get_usable_host_range)
    validate_gateway_for_subnet = staticmethod(validate_gateway_for_subnet)
    divide_subnet = staticmethod(divide_subnet)
    validate_mac_address = staticmethod(validate_mac_address)


subnet_service = VlanDhcpService()
