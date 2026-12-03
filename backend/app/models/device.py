from datetime import datetime, timezone
import json
from sqlalchemy import Column, String, Float, Boolean, DateTime, Text
from backend.app.database import Base

def utc_now():
    return datetime.now(timezone.utc)

class Device(Base):
    __tablename__ = "devices"

    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    name_uz = Column(String(100), nullable=True)
    name_ru = Column(String(100), nullable=True)
    device_type = Column(String(50), nullable=False, index=True)  # flow_meter, pressure_sensor, quality_sensor, valve, pump, reservoir
    zone = Column(String(50), nullable=False, index=True)
    status = Column(String(30), default="online")  # online, offline, fault, warning, maintenance
    is_active = Column(Boolean, default=True)

    current_value = Column(Float, default=0.0)
    target_value = Column(Float, default=0.0)
    unit = Column(String(20), default="")
    min_threshold = Column(Float, default=0.0)
    max_threshold = Column(Float, default=100.0)

    # Extra simulation state storage (JSON encoded)
    state_meta = Column(Text, default="{}")

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    def get_meta(self) -> dict:
        try:
            return json.loads(self.state_meta or "{}")
        except Exception:
            return {}

    def set_meta(self, data: dict):
        self.state_meta = json.dumps(data)
