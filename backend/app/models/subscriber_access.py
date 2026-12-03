import json
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, Index
from sqlalchemy.orm import relationship
from backend.app.database import Base
from backend.app.models.base import utc_now


class OpticalOlt(Base):
    """
    Virtual Optical Line Terminal (OLT) situated at Central Office or Aggregation Hub.
    Terminates PON optical trunks and connects to core IP/MPLS network.
    """
    __tablename__ = "optical_olts"

    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    model = Column(String(100), default="Huawei SmartAX MA5800-X7")
    vendor = Column(String(50), default="Huawei")
    management_ip = Column(String(50), nullable=False)
    mac_address = Column(String(50), nullable=False)
    location = Column(String(150), default="Central SCADA Optical Distribution Hub")
    district = Column(String(100), default="DMA-1 Central")
    total_pon_ports = Column(Integer, default=16)
    status = Column(String(30), default="online", index=True)  # online, offline, degraded
    uplink_bandwidth_gbps = Column(Float, default=40.0)
    is_simulated = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    pon_ports = relationship("OpticalPonPort", back_populates="olt", cascade="all, delete-orphan")
    onus = relationship("OpticalOnu", back_populates="olt")


class OpticalPonPort(Base):
    """
    PON interface module / port on an OLT (e.g. PON 1/1, PON 1/2).
    Feeds an Optical Distribution Network (ODN) tree via passive splitters.
    """
    __tablename__ = "optical_pon_ports"

    id = Column(String(50), primary_key=True, index=True)
    olt_id = Column(String(50), ForeignKey("optical_olts.id", ondelete="CASCADE"), nullable=False, index=True)
    port_number = Column(String(20), nullable=False, index=True)  # e.g. "PON 1/1"
    transceiver_class = Column(String(30), default="Class C+")     # Class B+, Class C+, Class C++
    tx_optical_power_dbm = Column(Float, default=4.5)              # Class C+ typical nominal +4.5 dBm
    rx_sensitivity_dbm = Column(Float, default=-32.0)              # Sensitivity threshold
    max_split_ratio = Column(Integer, default=64)                  # Max ONUs supported (1:64 or 1:128)
    admin_state = Column(String(20), default="up", index=True)     # up, down
    oper_state = Column(String(20), default="up", index=True)      # up, down, degraded
    wavelength_nm_down = Column(Integer, default=1490)             # Standard GPON downstream
    wavelength_nm_up = Column(Integer, default=1310)               # Standard GPON upstream
    is_simulated = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    olt = relationship("OpticalOlt", back_populates="pon_ports")
    onus = relationship("OpticalOnu", back_populates="pon_port")


class OpticalOnu(Base):
    """
    Virtual Optical Network Unit / Terminal (ONU/ONT) installed at customer premises,
    building risers, or water telemetry gateways.
    """
    __tablename__ = "optical_onus"

    id = Column(String(50), primary_key=True, index=True)
    serial_number = Column(String(50), unique=True, nullable=False, index=True)
    loid = Column(String(50), nullable=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    model = Column(String(100), default="EchoLife EG8145V5 GPON ONT")
    vendor = Column(String(50), default="Huawei")
    onu_type = Column(String(50), default="ftth_residential", index=True)  # ftth_residential, mdu_riser, smart_water_gateway

    olt_id = Column(String(50), ForeignKey("optical_olts.id", ondelete="SET NULL"), nullable=True, index=True)
    pon_port_id = Column(String(50), ForeignKey("optical_pon_ports.id", ondelete="SET NULL"), nullable=True, index=True)
    subscriber_id = Column(String(50), ForeignKey("subscribers.id", ondelete="SET NULL"), nullable=True, index=True)
    building_id = Column(String(50), ForeignKey("buildings.id", ondelete="SET NULL"), nullable=True, index=True)
    apartment_id = Column(Integer, ForeignKey("apartments.id", ondelete="SET NULL"), nullable=True, index=True)

    # ODN Physical Simulation Metrics
    fiber_distance_km = Column(Float, default=2.5)               # Distance from OLT in km
    splitter_ratio = Column(String(20), default="1:32")          # 1:8, 1:16, 1:32, 1:64
    rx_optical_power_dbm = Column(Float, default=-19.5)          # Calculated received optical power (dBm)
    tx_optical_power_dbm = Column(Float, default=2.2)            # ONU upstream transmit power (dBm)
    optical_loss_db = Column(Float, default=24.0)                # Total calculated attenuation (dB)
    added_attenuation_db = Column(Float, default=0.0)            # Manual simulation fault attenuation (e.g. bend)
    
    # Connection Status
    # online, offline, dying_gasp, fiber_cut, ranging
    status = Column(String(30), default="online", index=True)
    last_status_change = Column(DateTime, default=utc_now)
    ip_address = Column(String(50), default="10.0.2.100")
    mac_address = Column(String(50), default="52:54:00:88:01:01")

    # Local Access Configurations: Ethernet Ports & Wi-Fi Access
    ethernet_ports_json = Column(Text, default="[]")
    wifi_config_json = Column(Text, default="{}")

    is_simulated = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    olt = relationship("OpticalOlt", back_populates="onus")
    pon_port = relationship("OpticalPonPort", back_populates="onus")
    subscriber = relationship("Subscriber", back_populates="optical_onus")
    building = relationship("Building", back_populates="optical_onus")
    apartment = relationship("Apartment", back_populates="optical_onus")

    def get_ethernet_ports(self):
        try:
            return json.loads(self.ethernet_ports_json) if self.ethernet_ports_json else []
        except Exception:
            return []

    def set_ethernet_ports(self, ports_list):
        self.ethernet_ports_json = json.dumps(ports_list)

    def get_wifi_config(self):
        try:
            return json.loads(self.wifi_config_json) if self.wifi_config_json else {}
        except Exception:
            return {}

    def set_wifi_config(self, wifi_dict):
        self.wifi_config_json = json.dumps(wifi_dict)

    @property
    def signal_health(self) -> str:
        if self.rx_optical_power_dbm is None:
            return "unknown"
        if self.rx_optical_power_dbm >= -24.0:
            return "optimal"
        elif self.rx_optical_power_dbm >= -28.0:
            return "marginal"
        elif self.rx_optical_power_dbm >= -32.0:
            return "critical"
        else:
            return "los"
