import json
from typing import Dict, Any
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey, Index
from sqlalchemy.orm import relationship
from backend.app.database import Base
from backend.app.models.base import utc_now

class SensorReading(Base):
    """
    Time-series sensor telemetry readings captured from water meters.
    """
    __tablename__ = "sensor_readings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    meter_id = Column(String(50), ForeignKey("water_meters.id", ondelete="CASCADE"), nullable=False, index=True)
    timestamp = Column(DateTime, default=utc_now, index=True)
    reading_value = Column(Float, nullable=False)        # Cumulative volume m3
    pulse_count = Column(Integer, default=0)
    flow_rate = Column(Float, nullable=True)            # m3/h or L/min
    pressure = Column(Float, nullable=True)             # bar
    temperature = Column(Float, nullable=True)          # °C
    battery_pct = Column(Float, default=100.0)          # %
    signal_rssi = Column(Float, default=-65.0)          # dBm
    status_flags = Column(String(50), default="normal") # normal, leak, reverse_flow, burst, tamper

    water_meter = relationship("WaterMeter", back_populates="sensor_readings")

    __table_args__ = (
        Index("idx_meter_timestamp", "meter_id", "timestamp"),
    )


class WaterAlert(Base):
    """
    Operational, hydraulic, quality, or tamper alerts triggered by meters or analytical engines.
    Includes full metadata: Building, Floor, Apartment, Meter ID, Detection Time, Anomaly Type,
    Severity (Information, Warning, Critical), Measured Values, Recommended Inspection Action,
    and Suspected Leak indicator.
    """
    __tablename__ = "water_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    meter_id = Column(String(50), ForeignKey("water_meters.id", ondelete="SET NULL"), nullable=True, index=True)
    building_id = Column(String(50), ForeignKey("buildings.id", ondelete="SET NULL"), nullable=True, index=True)
    apartment_id = Column(Integer, ForeignKey("apartments.id", ondelete="SET NULL"), nullable=True, index=True)
    apartment_number = Column(String(20), nullable=True)
    floor_number = Column(Integer, nullable=True)
    alert_type = Column(String(50), nullable=False, index=True)  # continuous_flow, nighttime_consumption, sudden_increase, unusual_pattern, pressure_drop, communication_failure
    severity = Column(String(20), default="Warning", index=True) # Information, Warning, Critical
    title_uz = Column(String(200), nullable=False)
    title_ru = Column(String(200), nullable=False)
    description_uz = Column(Text, nullable=True)
    description_ru = Column(Text, nullable=True)
    measured_values = Column(Text, nullable=True)                # JSON serialized dict
    recommended_action = Column(Text, nullable=True)
    is_suspected_leak = Column(Boolean, default=False, index=True)
    is_acknowledged = Column(Boolean, default=False, index=True)
    is_resolved = Column(Boolean, default=False, index=True)
    timestamp = Column(DateTime, default=utc_now, index=True)
    acknowledged_at = Column(DateTime, nullable=True)
    acknowledged_by = Column(String(100), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    resolution_note = Column(Text, nullable=True)

    water_meter = relationship("WaterMeter", back_populates="water_alerts")
    building = relationship("Building", back_populates="water_alerts")
    apartment = relationship("Apartment", back_populates="water_alerts")

    @property
    def measured_values_dict(self) -> Dict[str, Any]:
        """Returns deserialized JSON dictionary of measured values."""
        if not self.measured_values:
            return {}
        try:
            return json.loads(self.measured_values)
        except Exception:
            return {}

    def to_dict(self) -> Dict[str, Any]:
        """Serializes alert to standard dictionary matching user requirements."""
        apt_no = self.apartment_number or (self.apartment.apartment_number if self.apartment else None)
        if apt_no:
            apt_no = str(apt_no).strip("'\"")

        return {
            "id": self.id,
            "building_id": self.building_id,
            "building_name": self.building.name if self.building else ("Bino #1" if self.building_id else None),
            "floor_number": self.floor_number,
            "apartment_id": self.apartment_id,
            "apartment_number": apt_no,
            "meter_id": self.meter_id,
            "detection_time": self.timestamp.isoformat() if self.timestamp else None,
            "anomaly_type": self.alert_type,
            "severity": self.severity,
            "title_uz": self.title_uz,
            "title_ru": self.title_ru,
            "description_uz": self.description_uz,
            "description_ru": self.description_ru,
            "measured_values": self.measured_values_dict,
            "recommended_inspection_action": self.recommended_action,
            "is_suspected_leak": bool(self.is_suspected_leak),
            "is_acknowledged": bool(self.is_acknowledged),
            "is_resolved": bool(self.is_resolved),
            "acknowledged_at": self.acknowledged_at.isoformat() if self.acknowledged_at else None,
            "acknowledged_by": self.acknowledged_by,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "resolution_note": self.resolution_note,
        }
