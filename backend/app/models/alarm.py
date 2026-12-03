from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from backend.app.database import Base

def utc_now():
    return datetime.now(timezone.utc)

class Alarm(Base):
    __tablename__ = "alarms"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String(50), nullable=True, index=True)
    node_id = Column(String(50), nullable=True, index=True)
    code = Column(String(50), nullable=False, index=True)
    
    title_uz = Column(String(200), nullable=False)
    title_ru = Column(String(200), nullable=False)
    description_uz = Column(String(500), nullable=True)
    description_ru = Column(String(500), nullable=True)
    
    severity = Column(String(20), default="warning", index=True)  # critical, warning, info
    category = Column(String(30), default="hydraulic", index=True) # hydraulic, quality, network, equipment
    
    is_acknowledged = Column(Boolean, default=False)
    is_resolved = Column(Boolean, default=False)
    
    timestamp = Column(DateTime, default=utc_now, index=True)
    acknowledged_at = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
