"""
NETWATER Simulator Virtual Water Sensor Engine Module.
STRICTLY SOFTWARE-BASED (NO PHYSICAL HARDWARE REQUIRED).

Features:
- Pure software virtual smart water meters
- Metrics simulation: flow rate (L/min), total volume (L), consumption (m³), simulated pressure (bar)
- Meter status and sensor communication telemetry
- Diurnal consumption modeling (morning, daytime, evening, nighttime low)
- Operating condition & anomaly simulations:
    * normal
    * continuous_flow
    * sudden_increase
    * pipe_leakage
    * pressure_drop
    * meter_failure
- Configurable simulation speed multiplier & pause/resume
- SQLite persistence integration
- Deterministic simulation mode for reproducible testing
- Explicit virtual sensor indicators
"""
from typing import Dict, Any, List, Optional, Tuple
from backend.app.services.sensor_engine import (
    VirtualWaterMeter,
    VirtualWaterMeterEngine,
    virtual_meter_engine,
    vse_engine,
    VirtualSensorEngine
)

def get_diurnal_period(hour: float) -> str:
    """Classifies simulated hour into diurnal consumption period."""
    return VirtualWaterMeter.get_diurnal_period(hour)

def calculate_virtual_consumption(
    initial_liters: float,
    flow_rate_lpm: float,
    duration_seconds: float
) -> Tuple[float, float]:
    """
    Calculates accumulated total volume in liters and consumption in cubic meters.
    Returns: (total_volume_liters, consumption_m3)
    """
    elapsed_minutes = max(0.0, duration_seconds / 60.0)
    delta_liters = max(0.0, flow_rate_lpm * elapsed_minutes)
    total_liters = round(initial_liters + delta_liters, 3)
    consumption_m3 = round(total_liters / 1000.0, 4)
    return total_liters, consumption_m3

def simulate_virtual_water_meter(
    meter_id: str = "WM-TEST-01",
    duration_minutes: int = 60,
    scenario: str = "normal",
    start_hour: float = 8.0,
    step_seconds: float = 60.0,
    seed: Optional[int] = 42
) -> List[Dict[str, Any]]:
    """
    Executes a deterministic or stochastic software simulation run for a virtual water meter.
    Returns list of periodic telemetry readings.
    """
    meter = VirtualWaterMeter(meter_id=meter_id, initial_reading_m3=10.0)
    meter.set_scenario(scenario)

    engine = VirtualWaterMeterEngine()
    engine.meters.clear()
    engine.register_meter(meter)
    engine.simulated_hour = start_hour

    if seed is not None:
        engine.set_deterministic(seed)
    else:
        engine.set_non_deterministic()

    steps = int(duration_minutes * 60 / step_seconds)
    telemetry_log = []

    for _ in range(steps):
        readings = engine.step(seconds=step_seconds)
        telemetry_log.append(readings[0])

    return telemetry_log

def create_virtual_meter(
    meter_id: str,
    meter_number: Optional[str] = None,
    initial_reading_m3: float = 0.0,
    nominal_pressure_bar: float = 3.5,
    building_id: Optional[str] = None,
    apartment_id: Optional[int] = None,
    subscriber_id: Optional[str] = None,
    capacity_factor: float = 1.0,
) -> VirtualWaterMeter:
    """Helper factory for creating configured virtual water meters."""
    return VirtualWaterMeter(
        meter_id=meter_id,
        meter_number=meter_number,
        initial_reading_m3=initial_reading_m3,
        nominal_pressure_bar=nominal_pressure_bar,
        building_id=building_id,
        apartment_id=apartment_id,
        subscriber_id=subscriber_id,
        capacity_factor=capacity_factor,
    )

def get_meter_engine() -> VirtualWaterMeterEngine:
    """Returns the global virtual water meter engine singleton."""
    return virtual_meter_engine

__all__ = [
    "VirtualWaterMeter",
    "VirtualWaterMeterEngine",
    "virtual_meter_engine",
    "vse_engine",
    "VirtualSensorEngine",
    "get_diurnal_period",
    "calculate_virtual_consumption",
    "simulate_virtual_water_meter",
    "create_virtual_meter",
    "get_meter_engine"
]
