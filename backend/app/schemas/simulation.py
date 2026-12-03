from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field

class SimulationControlRequest(BaseModel):
    action: str = Field(..., description="start, stop, pause, resume, reset, set_speed")
    speed_multiplier: Optional[float] = Field(default=1.0, ge=0.1, le=100.0)

class AnomalyInjectionRequest(BaseModel):
    anomaly_type: str = Field(
        ...,
        description="pipe_burst, low_pressure, contamination_turbidity, chlorine_failure, valve_jam, pump_trip, network_link_cut, cyber_jamming"
    )
    target_id: str = Field(..., description="Device ID or Link ID to target")
    intensity: float = Field(default=1.0, ge=0.0, le=5.0)  # Severity/intensity factor
    duration_seconds: Optional[int] = Field(default=60, ge=5, le=3600)

class ScenarioOut(BaseModel):
    id: str
    name_uz: str
    name_ru: str
    description_uz: str
    description_ru: str
    category: str
    difficulty: str
    is_active: bool

class SimulationStateOut(BaseModel):
    is_running: bool
    is_paused: bool
    speed_multiplier: float
    current_tick: int
    active_scenario: Optional[str] = None
    active_anomalies: List[Dict[str, Any]] = []
    simulation_time_iso: str

# Virtual Water Meter Schemas
class VirtualMeterReadingOut(BaseModel):
    meter_id: str
    meter_number: str
    flow_rate_lpm: float
    total_volume_liters: float
    consumption_m3: float
    pressure_bar: float
    meter_status: str
    communication_status: str
    timestamp: str
    battery_level: float
    signal_rssi: float
    pulse_count: int
    diurnal_period: str
    active_scenario: str
    is_virtual: bool = True
    is_simulated: bool = True
    hardware_present: bool = False
    sensor_type: str = "virtual_water_meter"
    simulation_notice: str = "SIMULATED SENSOR - STRICTLY NO HARDWARE"

class VirtualMeterScenarioRequest(BaseModel):
    scenario: str = Field(
        ...,
        description="normal, continuous_flow, sudden_increase, pipe_leakage, pressure_drop, meter_failure"
    )
    intensity: Optional[float] = Field(default=1.0, ge=0.1, le=10.0)

class SimulationStepRequest(BaseModel):
    seconds: Optional[float] = Field(default=60.0, ge=0.1, le=86400.0)
    persist: Optional[bool] = Field(default=False)

class SimulationPersistRequest(BaseModel):
    meter_ids: Optional[List[str]] = Field(default=None)

class DeterministicConfigRequest(BaseModel):
    seed: Optional[int] = Field(default=42)
    enabled: Optional[bool] = Field(default=True)
