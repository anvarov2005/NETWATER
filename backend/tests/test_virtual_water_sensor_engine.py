import pytest
import math
from datetime import datetime, timezone
from backend.app.services.sensor_engine import (
    VirtualWaterMeter,
    VirtualWaterMeterEngine,
    virtual_meter_engine,
    vse_engine
)
from simulator.sensor_engine import (
    get_diurnal_period,
    calculate_virtual_consumption,
    simulate_virtual_water_meter,
    create_virtual_meter,
    get_meter_engine
)
from backend.app.database import SessionLocal
from backend.app.models.water_meter import WaterMeter
from backend.app.models.reading import SensorReading


def test_virtual_water_meter_creation_and_identification():
    """Verifies pure software virtual water meter creation and strict hardware-free labeling."""
    meter = VirtualWaterMeter(
        meter_id="WM-TEST-01",
        meter_number="UZB-WM-0001",
        initial_reading_m3=12.5,
        nominal_pressure_bar=3.5,
        building_id="BLD-01",
        apartment_id=101,
        subscriber_id="SUB-001"
    )

    reading = meter.get_reading()

    # Strict software simulation indicators
    assert reading["is_virtual"] is True
    assert reading["is_simulated"] is True
    assert reading["hardware_present"] is False
    assert "STRICTLY NO HARDWARE" in reading["simulation_notice"]
    assert reading["sensor_type"] == "virtual_water_meter"

    # Core metric representations
    assert reading["meter_id"] == "WM-TEST-01"
    assert reading["meter_number"] == "UZB-WM-0001"
    assert reading["consumption_m3"] == 12.5
    assert reading["total_volume_liters"] == 12500.0
    assert reading["pulse_count"] == 12500
    assert reading["meter_status"] == "normal"
    assert reading["communication_status"] == "online"
    assert reading["pressure_bar"] == 3.5
    assert reading["battery_level"] == 100.0
    assert reading["signal_rssi"] == -65.0
    assert "timestamp" in reading


def test_realistic_diurnal_consumption_patterns():
    """
    Verifies realistic diurnal consumption phases:
    - Morning consumption: sharp peak (06:00 - 09:30)
    - Daytime consumption: moderate steady demand (09:30 - 17:30)
    - Evening consumption: secondary peak (17:30 - 22:30)
    - Nighttime low consumption: near zero / low trickle (22:30 - 06:00)
    """
    meter = VirtualWaterMeter(meter_id="WM-DIURNAL-01")

    # Diurnal period classification checks
    assert meter.get_diurnal_period(7.5) == "morning"
    assert meter.get_diurnal_period(12.0) == "daytime"
    assert meter.get_diurnal_period(19.5) == "evening"
    assert meter.get_diurnal_period(2.0) == "nighttime"
    assert meter.get_diurnal_period(23.5) == "nighttime"
    assert meter.get_diurnal_period(6.0) == "morning"
    assert meter.get_diurnal_period(9.5) == "daytime"
    assert meter.get_diurnal_period(17.5) == "evening"
    assert meter.get_diurnal_period(22.5) == "nighttime"

    # Evaluate flow rates across phases
    morning_flow = meter.get_base_flow_rate_lpm(7.75)   # 07:45 morning peak
    daytime_flow = meter.get_base_flow_rate_lpm(13.0)   # 13:00 daytime
    evening_flow = meter.get_base_flow_rate_lpm(19.5)   # 19:30 evening peak
    nighttime_flow = meter.get_base_flow_rate_lpm(3.0)  # 03:00 nighttime

    # Morning peak should be high (> 8.0 L/min, typically ~12 - 15 L/min)
    assert morning_flow >= 8.0
    # Evening peak should also be high (> 7.0 L/min, typically ~10 - 13 L/min)
    assert evening_flow >= 7.0
    # Daytime should be moderate (~2.0 - 5.5 L/min)
    assert 1.0 <= daytime_flow <= 6.0
    # Nighttime should be low baseline / near zero (<= 0.5 L/min)
    assert nighttime_flow <= 0.5

    # Morning and evening peaks are significantly higher than nighttime and daytime
    assert morning_flow > daytime_flow
    assert evening_flow > daytime_flow
    assert daytime_flow >= nighttime_flow


def test_anomaly_and_operating_scenarios():
    """
    Verifies all 6 required operating conditions and anomalies:
    1. normal
    2. continuous_flow
    3. sudden_increase
    4. pipe_leakage
    5. pressure_drop
    6. meter_failure
    """
    meter = VirtualWaterMeter(meter_id="WM-SCENARIO-01", nominal_pressure_bar=3.5)

    # 1. Normal operation at 08:00
    meter.set_scenario("normal")
    r_norm = meter.step(elapsed_seconds=60.0, current_hour=8.0)
    assert r_norm["meter_status"] == "normal"
    assert r_norm["communication_status"] == "online"
    assert r_norm["flow_rate_lpm"] > 5.0
    assert 2.5 <= r_norm["pressure_bar"] <= 4.0

    # 2. Continuous water flow (even at night 02:00)
    meter.set_scenario("continuous_flow", intensity=1.2)
    r_cont = meter.step(elapsed_seconds=60.0, current_hour=2.0)
    assert r_cont["meter_status"] == "continuous_flow"
    assert r_cont["communication_status"] == "online"
    assert r_cont["flow_rate_lpm"] >= 8.0  # Constant flow maintained at 2 AM
    assert r_cont["pressure_bar"] > 0

    # 3. Sudden consumption increase (surge / spike)
    meter.set_scenario("sudden_increase", intensity=1.5)
    r_surge = meter.step(elapsed_seconds=60.0, current_hour=12.0)
    assert r_surge["meter_status"] == "sudden_increase"
    assert r_surge["flow_rate_lpm"] >= 35.0  # Massive spike
    assert r_surge["pressure_bar"] < 2.5     # Significant dynamic hydraulic drop

    # 4. Pipe leakage simulation (persistent baseline leak offset)
    meter.set_scenario("pipe_leakage", intensity=1.0)
    r_leak = meter.step(elapsed_seconds=60.0, current_hour=3.0)  # at night
    assert r_leak["meter_status"] == "pipe_leakage"
    assert r_leak["flow_rate_lpm"] >= 3.5    # Unceasing leak flow at night
    assert r_leak["pressure_bar"] <= 3.0     # Pressure drop due to leak

    # 5. Pressure drop simulation (hydraulic supply failure)
    meter.set_scenario("pressure_drop", intensity=1.0)
    r_drop = meter.step(elapsed_seconds=60.0, current_hour=8.0)
    assert r_drop["meter_status"] == "pressure_drop"
    assert r_drop["pressure_bar"] <= 1.2     # Severe hydraulic loss
    # Flow is throttled by low pressure
    assert r_drop["flow_rate_lpm"] < r_norm["flow_rate_lpm"]

    # 6. Meter failure simulation (sensor communication loss)
    meter.set_scenario("meter_failure")
    r_fail = meter.step(elapsed_seconds=60.0, current_hour=8.0)
    assert r_fail["meter_status"] == "meter_failure"
    assert r_fail["communication_status"] == "offline"
    assert r_fail["signal_rssi"] == -120.0
    assert r_fail["flow_rate_lpm"] == 0.0
    assert r_fail["pressure_bar"] == 0.0


def test_simulation_speed_and_pause_resume():
    """Verifies configurable simulation speed and pause/resume execution controls."""
    engine = VirtualWaterMeterEngine()
    engine.meters.clear()

    meter = VirtualWaterMeter(meter_id="WM-SPEED-01", initial_reading_m3=1.0)
    engine.register_meter(meter)

    # 1. Normal run 60 seconds at 1.0x
    engine.set_speed(1.0)
    initial_volume = meter.total_volume_liters
    engine.step(seconds=60.0)
    vol_1x = meter.total_volume_liters - initial_volume
    assert vol_1x > 0

    # 2. Run with Pause
    engine.pause()
    assert engine.is_paused is True
    vol_before_pause = meter.total_volume_liters
    engine.step(seconds=60.0)
    # Total volume must remain unchanged while paused
    assert meter.total_volume_liters == vol_before_pause

    # 3. Resume and 2x speed
    engine.resume()
    assert engine.is_paused is False
    engine.set_speed(2.0)
    vol_before_2x = meter.total_volume_liters
    engine.step(seconds=60.0)
    vol_2x = meter.total_volume_liters - vol_before_2x

    # 2x speed step should accumulate roughly twice as much volume as 1x
    ratio = vol_2x / vol_1x
    assert 1.6 <= ratio <= 2.4


def test_deterministic_simulation_mode():
    """
    Verifies that enabling deterministic mode with a fixed seed produces identical,
    reproducible sequences of flow rates, volumes, and pressures across runs.
    """
    # Run 1 with seed 42
    engine1 = VirtualWaterMeterEngine()
    engine1.meters.clear()
    m1 = VirtualWaterMeter(meter_id="WM-DET-01", initial_reading_m3=5.0)
    engine1.register_meter(m1)
    engine1.set_deterministic(seed=42)

    history1 = []
    for _ in range(5):
        readings = engine1.step(seconds=60.0)
        history1.append(readings[0])

    # Run 2 with seed 42
    engine2 = VirtualWaterMeterEngine()
    engine2.meters.clear()
    m2 = VirtualWaterMeter(meter_id="WM-DET-01", initial_reading_m3=5.0)
    engine2.register_meter(m2)
    engine2.set_deterministic(seed=42)

    history2 = []
    for _ in range(5):
        readings = engine2.step(seconds=60.0)
        history2.append(readings[0])

    # Exact deterministic identity assertion
    for r1, r2 in zip(history1, history2):
        assert r1["flow_rate_lpm"] == r2["flow_rate_lpm"]
        assert r1["total_volume_liters"] == r2["total_volume_liters"]
        assert r1["consumption_m3"] == r2["consumption_m3"]
        assert r1["pressure_bar"] == r2["pressure_bar"]

    # Run 3 with seed 99 (should diverge)
    engine3 = VirtualWaterMeterEngine()
    engine3.meters.clear()
    m3 = VirtualWaterMeter(meter_id="WM-DET-01", initial_reading_m3=5.0)
    engine3.register_meter(m3)
    engine3.set_deterministic(seed=99)

    readings3 = engine3.step(seconds=60.0)
    # The flow rate from different seeds will differ due to PRNG noise
    assert readings3[0]["flow_rate_lpm"] != history1[0]["flow_rate_lpm"] or readings3[0]["pressure_bar"] != history1[0]["pressure_bar"]


def test_sqlite_persistence():
    """Verifies saving virtual water meter readings into SQLite database."""
    db = SessionLocal()
    try:
        engine = VirtualWaterMeterEngine()
        engine.meters.clear()

        test_meter_id = "WM-SQLITE-TEST"
        vm = VirtualWaterMeter(
            meter_id=test_meter_id,
            meter_number="UZB-SQL-099",
            initial_reading_m3=24.5000,
            nominal_pressure_bar=3.6,
            building_id="BLD-01",
            apartment_id=101
        )
        engine.register_meter(vm)

        # Step simulation to accumulate some flow
        engine.step(seconds=120.0)

        # Persist to database
        persisted_count = engine.persist_to_db(db)
        assert persisted_count == 1

        # Verify record in sensor_readings table
        reading_record = (
            db.query(SensorReading)
            .filter(SensorReading.meter_id == test_meter_id)
            .order_by(SensorReading.id.desc())
            .first()
        )
        assert reading_record is not None
        assert reading_record.reading_value == vm.consumption_m3
        assert reading_record.flow_rate == vm.flow_rate_lpm
        assert reading_record.pressure == vm.pressure_bar
        assert reading_record.pulse_count == vm.pulse_count
        assert "virtual:" in reading_record.status_flags

        # Verify record in water_meters table was updated
        meter_record = db.query(WaterMeter).filter(WaterMeter.id == test_meter_id).first()
        assert meter_record is not None
        assert meter_record.current_reading == vm.consumption_m3
        assert meter_record.last_reading_at is not None
        assert meter_record.battery_level == vm.battery_level
    finally:
        db.close()


def test_simulator_package_exports():
    """Verifies that simulator.sensor_engine exports helper functions and interfaces."""
    # 1. get_diurnal_period
    assert get_diurnal_period(8.0) == "morning"
    assert get_diurnal_period(14.0) == "daytime"
    assert get_diurnal_period(20.0) == "evening"
    assert get_diurnal_period(1.0) == "nighttime"

    # 2. calculate_virtual_consumption
    tot_l, cons_m3 = calculate_virtual_consumption(initial_liters=1000.0, flow_rate_lpm=10.0, duration_seconds=60.0)
    assert tot_l == 1010.0
    assert cons_m3 == 1.01

    # 3. create_virtual_meter
    vm = create_virtual_meter(meter_id="WM-FACTORY-01", initial_reading_m3=2.0)
    assert vm.meter_id == "WM-FACTORY-01"
    assert vm.is_virtual is True

    # 4. get_meter_engine
    eng = get_meter_engine()
    assert eng is not None
    assert isinstance(eng, VirtualWaterMeterEngine)

    # 5. simulate_virtual_water_meter
    history = simulate_virtual_water_meter(
        meter_id="WM-SIM-RUN",
        duration_minutes=5,
        scenario="continuous_flow",
        seed=123
    )
    assert len(history) == 5
    assert history[0]["meter_status"] == "continuous_flow"
    assert history[0]["is_virtual"] is True


def test_api_virtual_meter_endpoints(client):
    """Verifies simulation REST API endpoints for virtual water meters."""
    # 1. Get all meters
    resp = client.get("/api/simulation/meters")
    assert resp.status_code == 200
    meters = resp.json()
    assert len(meters) >= 1
    sample = meters[0]
    assert "flow_rate_lpm" in sample
    assert "consumption_m3" in sample
    assert "total_volume_liters" in sample
    assert sample["is_virtual"] is True
    assert sample["hardware_present"] is False

    # 2. Get specific meter
    meter_id = sample["meter_id"]
    resp = client.get(f"/api/simulation/meters/{meter_id}")
    assert resp.status_code == 200
    assert resp.json()["meter_id"] == meter_id

    # 3. Set scenario on meter
    resp = client.post(
        f"/api/simulation/meters/{meter_id}/scenario",
        json={"scenario": "continuous_flow", "intensity": 1.5}
    )
    assert resp.status_code == 200
    assert resp.json()["success"] is True

    # 4. Step simulation with persist=True
    resp = client.post("/api/simulation/step", json={"seconds": 60.0, "persist": True})
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["persisted_readings"] >= 1

    # 5. Configure deterministic mode
    resp = client.post("/api/simulation/deterministic", json={"seed": 77, "enabled": True})
    assert resp.status_code == 200
    assert resp.json()["is_deterministic"] is True

    # 6. Engine summary
    resp = client.get("/api/simulation/engine-summary")
    assert resp.status_code == 200
    summary = resp.json()
    assert "total_flow_rate_lpm" in summary
    assert "average_pressure_bar" in summary
    assert summary["is_virtual"] is True

    # 7. Reset scenarios
    resp = client.post("/api/simulation/meters/reset-scenarios")
    assert resp.status_code == 200
    assert resp.json()["success"] is True

    # 8. Error handling: non-existent meter
    resp = client.get("/api/simulation/meters/WM-NONEXISTENT-999")
    assert resp.status_code == 404

    # 9. Error handling: invalid scenario
    resp = client.post(
        f"/api/simulation/meters/{meter_id}/scenario",
        json={"scenario": "invalid_magic_scenario"}
    )
    assert resp.status_code == 400

    # 10. Sync meters endpoint
    resp = client.post("/api/simulation/sync-meters")
    assert resp.status_code == 200
    assert resp.json()["success"] is True


def test_vse_macro_and_micro_integration():
    """Verifies seamless coupling between macro VSE physics and micro virtual water meters."""
    # Ensure vse_engine has meter_engine
    assert vse_engine.meter_engine is not None
    assert isinstance(vse_engine.meter_engine, VirtualWaterMeterEngine)

    initial_tick = vse_engine.meter_engine.current_tick
    vse_engine.step_physics_simulation()
    assert vse_engine.meter_engine.current_tick == initial_tick + 1

    # Pause propagation
    vse_engine.pause()
    assert vse_engine.is_paused is True
    assert vse_engine.meter_engine.is_paused is True

    # Resume propagation
    vse_engine.resume()
    assert vse_engine.is_paused is False
    assert vse_engine.meter_engine.is_paused is False

    # Speed propagation
    vse_engine.set_speed(3.5)
    assert vse_engine.speed_multiplier == 3.5
    assert vse_engine.meter_engine.speed_multiplier == 3.5

    # Reset speed
    vse_engine.set_speed(1.0)


def test_scenario_validation_and_reset():
    """Verifies scenario validation, intensity bounds, and scenario resets."""
    meter = VirtualWaterMeter(meter_id="WM-VAL-01")

    # Invalid scenario raises ValueError
    with pytest.raises(ValueError, match="Invalid scenario"):
        meter.set_scenario("radioactive_leak")

    # Valid scenarios
    for sc in ("normal", "continuous_flow", "sudden_increase", "pipe_leakage", "pressure_drop", "meter_failure"):
        meter.set_scenario(sc, intensity=2.0)
        assert meter.active_scenario == sc
        assert meter.scenario_intensity == 2.0

    # Reset
    meter.reset_scenario()
    assert meter.active_scenario == "normal"
    assert meter.scenario_intensity == 1.0
    assert meter.meter_status == "normal"
    assert meter.communication_status == "online"


def test_all_meters_scenario_broadcast_and_summary():
    """Verifies setting scenarios on 'ALL' meters and reading engine state summary."""
    engine = VirtualWaterMeterEngine()
    assert len(engine.meters) >= 20

    # Broadcast pipe leakage to ALL
    engine.set_meter_scenario("ALL", "pipe_leakage", intensity=1.2)
    for m in engine.meters.values():
        assert m.active_scenario == "pipe_leakage"

    # Step simulation
    readings = engine.step(seconds=60.0)
    for r in readings:
        assert r["meter_status"] == "pipe_leakage"
        assert r["flow_rate_lpm"] >= 3.0

    # Engine summary
    summary = engine.get_engine_state()
    assert summary["anomalous_meters_count"] == len(engine.meters)
    assert summary["is_virtual"] is True
    assert summary["hardware_present"] is False
    assert summary["total_flow_rate_lpm"] > 0

    # Reset all
    engine.reset_all_scenarios()
    for m in engine.meters.values():
        assert m.active_scenario == "normal"

