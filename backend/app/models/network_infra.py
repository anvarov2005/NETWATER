from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Index, Text
from sqlalchemy.orm import relationship
from backend.app.database import Base
from backend.app.models.base import utc_now

class NetworkDevice(Base):
    """
    Physical or virtual network infrastructure nodes
    (e.g. Industrial Routers, Core Gateways, Managed Switches, Firewalls, RTUs).
    """
    __tablename__ = "network_devices"

    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    device_type = Column(String(50), nullable=False, index=True)  # router, switch, server, pc, access_point
    model = Column(String(100), nullable=True)
    serial_number = Column(String(100), unique=True, nullable=False, index=True)
    location = Column(String(100), nullable=True)
    management_ip = Column(String(50), nullable=True, index=True)
    mac_address = Column(String(50), nullable=True, index=True)
    port_count = Column(Integer, default=4)
    configuration = Column(Text, nullable=True)
    building_id = Column(String(50), ForeignKey("buildings.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(30), default="online", index=True)  # online, offline, degraded, maintenance
    cpu_utilization = Column(Float, default=15.0)
    memory_utilization = Column(Float, default=25.0)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    building = relationship("Building", back_populates="network_devices")
    interfaces = relationship("NetworkInterface", back_populates="network_device", cascade="all, delete-orphan")


class NetworkInterface(Base):
    """
    Physical or logical network ports and interfaces on network devices
    (e.g. eth0, sfp1, wlan0, lora0, rs485).
    """
    __tablename__ = "network_interfaces"

    id = Column(String(50), primary_key=True, index=True)
    network_device_id = Column(String(50), ForeignKey("network_devices.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(50), nullable=False)  # eth0, sfp1, wlan0, lora0
    mac_address = Column(String(50), unique=True, nullable=False, index=True)
    interface_type = Column(String(50), default="ethernet_1g")  # ethernet_1g, ethernet_10g, fiber_sfp, wifi, lorawan, serial_rs485
    mtu = Column(Integer, default=1500)
    speed_mbps = Column(Float, default=1000.0)
    is_admin_up = Column(Boolean, default=True)
    is_oper_up = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    network_device = relationship("NetworkDevice", back_populates="interfaces")
    ip_addresses = relationship("IPAddress", back_populates="interface", cascade="all, delete-orphan")
    connections_out = relationship("NetworkConnection", foreign_keys="NetworkConnection.source_interface_id", back_populates="source_interface")
    connections_in = relationship("NetworkConnection", foreign_keys="NetworkConnection.target_interface_id", back_populates="target_interface")

    __table_args__ = (
        Index("idx_dev_ifname", "network_device_id", "name", unique=True),
    )


class IPAddress(Base):
    """
    IPv4 or IPv6 network addresses assigned to interfaces.
    """
    __tablename__ = "ip_addresses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    interface_id = Column(String(50), ForeignKey("network_interfaces.id", ondelete="CASCADE"), nullable=True, index=True)
    ip_address = Column(String(50), unique=True, nullable=False, index=True)
    subnet_mask = Column(String(50), default="255.255.255.0")
    gateway = Column(String(50), nullable=True)
    ip_version = Column(Integer, default=4)
    is_dhcp = Column(Boolean, default=False)
    is_primary = Column(Boolean, default=True)
    assigned_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    interface = relationship("NetworkInterface", back_populates="ip_addresses")


class NetworkConnection(Base):
    """
    Physical or wireless interconnect links between interfaces.
    """
    __tablename__ = "network_connections"

    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=True)
    source_interface_id = Column(String(50), ForeignKey("network_interfaces.id", ondelete="CASCADE"), nullable=False, index=True)
    target_interface_id = Column(String(50), ForeignKey("network_interfaces.id", ondelete="CASCADE"), nullable=False, index=True)
    connection_type = Column(String(50), default="cat6a_ethernet")  # fiber_single_mode, cat6a_ethernet, wireless_rf, cellular
    bandwidth_mbps = Column(Float, default=1000.0)
    latency_ms = Column(Float, default=2.0)
    packet_loss_pct = Column(Float, default=0.0)
    status = Column(String(30), default="up", index=True)  # up, down, degraded
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    source_interface = relationship("NetworkInterface", foreign_keys=[source_interface_id], back_populates="connections_out")
    target_interface = relationship("NetworkInterface", foreign_keys=[target_interface_id], back_populates="connections_in")
