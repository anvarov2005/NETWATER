import pytest
from backend.app.services.sensor_engine import vse_engine

def test_vse_initial_devices():
    devices = vse_engine.get_all_devices()
    assert len(devices) >= 10
    ids = [d["id"] for d in devices]
    assert "FM-01" in ids
    assert "PS-01" in ids
    assert "VLV-01" in ids
    assert "PUMP-01" in ids
    assert "TNK-01" in ids

def test_diurnal_curve():
    # Morning peak should be higher than night dip
    morning_factor = vse_engine._get_diurnal_factor(8.0)
    night_factor = vse_engine._get_diurnal_factor(3.0)
    assert morning_factor > night_factor
    assert morning_factor > 1.2
    assert night_factor < 0.8

def test_physics_step():
    initial_volume = vse_engine.devices_state["FM-01"]["total_volume"]
    vse_engine.step_physics_simulation()
    updated_volume = vse_engine.devices_state["FM-01"]["total_volume"]
    assert updated_volume >= initial_volume
    assert vse_engine.devices_state["PS-01"]["pressure"] > 0

def test_device_controls():
    # Valve control
    vse_engine.set_device_control("VLV-01", "throttle", 45.0)
    assert vse_engine.devices_state["VLV-01"]["percent_open"] == 45.0

    vse_engine.set_device_control("VLV-01", "close")
    assert vse_engine.devices_state["VLV-01"]["percent_open"] == 0.0

    vse_engine.set_device_control("VLV-01", "open")
    assert vse_engine.devices_state["VLV-01"]["percent_open"] == 100.0

    # Pump control
    vse_engine.set_device_control("PUMP-01", "stop")
    assert vse_engine.devices_state["PUMP-01"]["is_running"] is False
    vse_engine.set_device_control("PUMP-01", "start", 1450.0)
    assert vse_engine.devices_state["PUMP-01"]["is_running"] is True

def test_anomaly_injection_and_clear():
    vse_engine.inject_anomaly("pipe_burst", "FM-03", intensity=2.0, duration_seconds=120)
    assert "FM-03" in vse_engine.active_anomalies
    vse_engine.step_physics_simulation()
    assert vse_engine.devices_state["PS-03"]["status"] == "fault"

    vse_engine.clear_anomaly("FM-03")
    assert "FM-03" not in vse_engine.active_anomalies
