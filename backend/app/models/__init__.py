from backend.app.models.base import utc_now
from backend.app.models.user import Role, User
from backend.app.models.building import Building, Floor, Apartment
from backend.app.models.subscriber import Subscriber
from backend.app.models.water_meter import AccessDevice, WaterMeter
from backend.app.models.reading import SensorReading, WaterAlert
from backend.app.models.network_infra import NetworkDevice, NetworkInterface, IPAddress, NetworkConnection
from backend.app.models.audit import AuditLog

# SCADA Telemetry Models
from backend.app.models.device import Device
from backend.app.models.telemetry import Telemetry
from backend.app.models.network import (
    NetworkNode, NetworkLink, NetworkTopologyPreset, NetworkEvent,
    NetworkVlan, DhcpPool, DhcpLease
)
from backend.app.models.alarm import Alarm
from backend.app.models.subscriber_access import OpticalOlt, OpticalPonPort, OpticalOnu

__all__ = [
    "utc_now",
    "Role",
    "User",
    "Building",
    "Floor",
    "Apartment",
    "Subscriber",
    "AccessDevice",
    "WaterMeter",
    "SensorReading",
    "WaterAlert",
    "NetworkDevice",
    "NetworkInterface",
    "IPAddress",
    "NetworkConnection",
    "AuditLog",
    "Device",
    "Telemetry",
    "NetworkNode",
    "NetworkLink",
    "NetworkTopologyPreset",
    "NetworkEvent",
    "NetworkVlan",
    "DhcpPool",
    "DhcpLease",
    "Alarm",
    "OpticalOlt",
    "OpticalPonPort",
    "OpticalOnu"
]
