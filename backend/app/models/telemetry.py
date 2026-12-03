from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Index
from backend.app.database import Base

def utc_now():
    return datetime.now(timezone.utc)

class Telemetry(Base):
    __tablename__ = "telemetry"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String(50), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True)
    timestamp = Column(DateTime, default=utc_now, index=True)

    # Hydraulic parameters
    pressure = Column(Float, nullable=True)        # bar
    flow_rate = Column(Float, nullable=True)       # m3/h
    total_volume = Column(Float, nullable=True)    # m3

    # Water Quality parameters
    ph = Column(Float, nullable=True)              # pH units (6.5 - 8.5)
    turbidity = Column(Float, nullable=True)       # NTU (< 1.5)
    chlorine = Column(Float, nullable=True)        # mg/L (0.2 - 0.5)
    temperature = Column(Float, nullable=True)     # °C
    conductivity = Column(Float, nullable=True)    # uS/cm

    # Equipment telemetry
    power_kw = Column(Float, nullable=True)        # kW
    level_percent = Column(Float, nullable=True)   # %
    battery_level = Column(Float, default=100.0)   # %
    signal_strength = Column(Float, default=-65.0) # dBm

    __table_args__ = (
        Index("idx_dev_timestamp", "device_id", "timestamp"),
    )
