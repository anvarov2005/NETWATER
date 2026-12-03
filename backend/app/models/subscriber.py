from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Index
from sqlalchemy.orm import relationship
from backend.app.database import Base
from backend.app.models.base import utc_now

class Subscriber(Base):
    __tablename__ = "subscribers"

    id = Column(String(50), primary_key=True, index=True)
    account_number = Column(String(50), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, unique=True, index=True)
    apartment_id = Column(Integer, ForeignKey("apartments.id", ondelete="SET NULL"), nullable=True, index=True)
    full_name = Column(String(100), nullable=False, index=True)
    phone = Column(String(30), nullable=False)
    email = Column(String(100), nullable=True)
    address = Column(String(255), nullable=True)
    status = Column(String(30), default="active", index=True)  # active, suspended, terminated
    balance = Column(Float, default=0.0)
    assigned_device_id = Column(String(50), nullable=True, index=True)
    assigned_ip = Column(String(50), nullable=True, index=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    user = relationship("User", back_populates="subscriber")
    apartment = relationship("Apartment", back_populates="subscribers")
    water_meters = relationship("WaterMeter", back_populates="subscriber")
    optical_onus = relationship("OpticalOnu", back_populates="subscriber")
