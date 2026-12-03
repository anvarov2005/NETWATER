from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict

class DeviceBase(BaseModel):
    name: str = Field(..., max_length=100)
    name_uz: Optional[str] = None
    name_ru: Optional[str] = None
    device_type: str = Field(..., description="flow_meter, pressure_sensor, quality_sensor, valve, pump, reservoir")
    zone: str = Field(..., max_length=50)
    status: str = Field(default="online")
    is_active: bool = True
    current_value: float = 0.0
    target_value: float = 0.0
    unit: str = ""
    min_threshold: float = 0.0
    max_threshold: float = 100.0
    state_meta: Optional[str] = "{}"

class DeviceCreate(DeviceBase):
    id: str = Field(..., min_length=2, max_length=50)

class DeviceUpdate(BaseModel):
    name: Optional[str] = None
    name_uz: Optional[str] = None
    name_ru: Optional[str] = None
    status: Optional[str] = None
    is_active: Optional[bool] = None
    current_value: Optional[float] = None
    target_value: Optional[float] = None
    min_threshold: Optional[float] = None
    max_threshold: Optional[float] = None
    state_meta: Optional[str] = None

class DeviceControlAction(BaseModel):
    action: str = Field(..., description="open, close, throttle, start, stop, calibrate, inject_leak, clear_fault")
    value: Optional[float] = None
    reason: Optional[str] = "Operator manual command"

class DeviceOut(DeviceBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    updated_at: datetime
    meta_dict: Optional[Dict[str, Any]] = None
