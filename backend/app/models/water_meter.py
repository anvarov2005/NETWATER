from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Index
from sqlalchemy.orm import relationship
from backend.app.database import Base
from backend.app.models.base import utc_now

class AccessDevice(Base):
    """
    Building-level or Riser-level Access / Concentrator Device
    (e.g. M-Bus Master, LoRaWAN Concentrator Gateway, Optical Head, RS-485 Gateway).
    """
    __tablename__ = "access_devices"

    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    model = Column(String(100), nullable=False)
    serial_number = Column(String(100), unique=True, nullable=False, index=True)
    ip_address = Column(String(50), nullable=True)
    mac_address = Column(String(50), nullable=True)
    protocol = Column(String(50), default="M-Bus")  # M-Bus, Wireless-M-Bus, LoRaWAN, Modbus-RTU, MQTT
    building_id = Column(String(50), ForeignKey("buildings.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(30), default="online", index=True)  # online, offline, degraded, maintenance
    firmware_version = Column(String(30), nullable=True)
    last_heartbeat = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    building = relationship("Building", back_populates="access_devices")
    water_meters = relationship("WaterMeter", back_populates="access_device")


class WaterMeter(Base):
    """
    Physical or virtual smart water meters installed at residential apartments or industrial feeds.
    """
    __tablename__ = "water_meters"

    id = Column(String(50), primary_key=True, index=True)  # Meter serial ID (e.g. WM-B1-F1-01)
    meter_number = Column(String(50), unique=True, nullable=False, index=True)
    meter_type = Column(String(50), default="cold_water", index=True)  # cold_water, hot_water, ultrasonic, electromagnetic
    diameter_mm = Column(Integer, default=15)
    building_id = Column(String(50), ForeignKey("buildings.id", ondelete="SET NULL"), nullable=True, index=True)
    apartment_id = Column(Integer, ForeignKey("apartments.id", ondelete="SET NULL"), nullable=True, index=True)
    subscriber_id = Column(String(50), ForeignKey("subscribers.id", ondelete="SET NULL"), nullable=True, index=True)
    access_device_id = Column(String(50), ForeignKey("access_devices.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(30), default="active", index=True)  # active, tampered, leak_suspected, offline, fault
    initial_reading = Column(Float, default=0.0)
    current_reading = Column(Float, default=0.0)
    last_reading_at = Column(DateTime, nullable=True)
    battery_level = Column(Float, default=100.0)
    install_date = Column(DateTime, default=utc_now)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    building = relationship("Building", back_populates="water_meters")
    apartment = relationship("Apartment", back_populates="water_meters")
    subscriber = relationship("Subscriber", back_populates="water_meters")
    access_device = relationship("AccessDevice", back_populates="water_meters")
    sensor_readings = relationship("SensorReading", back_populates="water_meter", cascade="all, delete-orphan")
    water_alerts = relationship("WaterAlert", back_populates="water_meter")
