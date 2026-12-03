from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict

class TelemetryBase(BaseModel):
    device_id: str
    pressure: Optional[float] = None
    flow_rate: Optional[float] = None
    total_volume: Optional[float] = None
    ph: Optional[float] = None
    turbidity: Optional[float] = None
    chlorine: Optional[float] = None
    temperature: Optional[float] = None
    conductivity: Optional[float] = None
    power_kw: Optional[float] = None
    level_percent: Optional[float] = None
    battery_level: Optional[float] = 100.0
    signal_strength: Optional[float] = -65.0

class TelemetryCreate(TelemetryBase):
    timestamp: Optional[datetime] = None

class TelemetryOut(TelemetryBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    timestamp: datetime

class DistrictWaterBalance(BaseModel):
    total_inflow_m3h: float
    total_outflow_m3h: float
    net_storage_change_m3h: float
    estimated_loss_m3h: float
    loss_percentage: float
    average_system_pressure_bar: float
    active_meters_count: int
    active_alarms_count: int
