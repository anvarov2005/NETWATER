import json
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Index, Text
from sqlalchemy.orm import relationship
from backend.app.database import Base
from backend.app.models.base import utc_now

class Building(Base):
    __tablename__ = "buildings"

    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    address = Column(String(255), nullable=False)
    district = Column(String(100), nullable=False, index=True)  # e.g. DMA-1 Center, DMA-2 Industrial, DMA-3 Residential
    total_floors = Column(Integer, default=1)
    total_apartments = Column(Integer, default=1)
    gps_lat = Column(Float, nullable=True)
    gps_lng = Column(Float, nullable=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    floors = relationship("Floor", back_populates="building", cascade="all, delete-orphan")
    apartments = relationship("Apartment", back_populates="building", cascade="all, delete-orphan")
    water_meters = relationship("WaterMeter", back_populates="building")
    access_devices = relationship("AccessDevice", back_populates="building")
    network_devices = relationship("NetworkDevice", back_populates="building")
    water_alerts = relationship("WaterAlert", back_populates="building")
    optical_onus = relationship("OpticalOnu", back_populates="building")


class Floor(Base):
    __tablename__ = "floors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    building_id = Column(String(50), ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False, index=True)
    floor_number = Column(Integer, nullable=False, index=True)
    description = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    building = relationship("Building", back_populates="floors")
    apartments = relationship("Apartment", back_populates="floor", cascade="all, delete-orphan")


class Apartment(Base):
    __tablename__ = "apartments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    building_id = Column(String(50), ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False, index=True)
    floor_id = Column(Integer, ForeignKey("floors.id", ondelete="CASCADE"), nullable=False, index=True)
    apartment_number = Column(String(20), nullable=False, index=True)
    resident_name = Column(String(100), nullable=True)
    contact_phone = Column(String(30), nullable=True)
    area_sqm = Column(Float, nullable=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    building = relationship("Building", back_populates="apartments")
    floor = relationship("Floor", back_populates="apartments")
    subscribers = relationship("Subscriber", back_populates="apartment")
    water_meters = relationship("WaterMeter", back_populates="apartment")
    water_alerts = relationship("WaterAlert", back_populates="apartment")
    optical_onus = relationship("OpticalOnu", back_populates="apartment")
    history = relationship("ApartmentHistory", back_populates="apartment", cascade="all, delete-orphan", order_by="ApartmentHistory.created_at.desc()")

    __table_args__ = (
        Index("idx_building_apt", "building_id", "apartment_number", unique=True),
    )


class ApartmentHistory(Base):
    """
    Audit and lifecycle event history log for an apartment.
    Tracks resident move-ins, tenancy transfers, device assignments,
    IP address reconfigurations, optical topology connections, and inspections.
    """
    __tablename__ = "apartment_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    apartment_id = Column(Integer, ForeignKey("apartments.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(50), nullable=False, index=True)  # resident_registered, resident_updated, subscriber_assigned, subscriber_unassigned, device_assigned, device_unlinked, ip_assigned, topology_connected, meter_installed, note, inspection
    title = Column(String(150), nullable=False)
    description = Column(String(500), nullable=True)
    subscriber_id = Column(String(50), ForeignKey("subscribers.id", ondelete="SET NULL"), nullable=True, index=True)
    performed_by = Column(String(100), default="system")
    metadata_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=utc_now, index=True)

    apartment = relationship("Apartment", back_populates="history")
    subscriber = relationship("Subscriber")

    def get_metadata(self) -> dict:
        try:
            return json.loads(self.metadata_json) if self.metadata_json else {}
        except Exception:
            return {}

    def set_metadata(self, data: dict):
        self.metadata_json = json.dumps(data)
