from datetime import datetime, timezone
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models.audit import AuditLog
from backend.app.schemas.simulation import (
    SimulationControlRequest, AnomalyInjectionRequest, ScenarioOut, SimulationStateOut,
    VirtualMeterReadingOut, VirtualMeterScenarioRequest, SimulationStepRequest,
    SimulationPersistRequest, DeterministicConfigRequest
)
from backend.app.services.sensor_engine import vse_engine, virtual_meter_engine
from backend.app.services.network_engine import network_simulator
from backend.app.services.scenario_manager import scenario_manager
from backend.app.services.mqtt_service import mqtt_simulator
from backend.app.api.auth import require_roles
from backend.app.models.user import User

router = APIRouter(prefix="/api/simulation", tags=["Simulation Engine Controls"])

@router.get("/state", response_model=SimulationStateOut)
def get_simulation_state():
    """Returns the current state of the Virtual Sensor Engine and Network Simulator."""
    return SimulationStateOut(
        is_running=vse_engine.is_running,
        is_paused=vse_engine.is_paused,
        speed_multiplier=vse_engine.speed_multiplier,
        current_tick=vse_engine.current_tick,
        active_scenario=scenario_manager.active_scenario_id,
        active_anomalies=list(vse_engine.active_anomalies.values()),
        simulation_time_iso=datetime.now(timezone.utc).isoformat()
    )

@router.post("/control")
def control_simulation(
    req: SimulationControlRequest,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator", "water_operator"])),
    db: Session = Depends(get_db)
):
    """Controls simulation execution: start, pause, resume, reset, set_speed."""
    action = req.action.lower()
    if action == "start":
        vse_engine.start()
        network_simulator.start()
    elif action == "pause":
        vse_engine.pause()
    elif action == "resume":
        vse_engine.resume()
    elif action == "reset":
        vse_engine.clear_all_anomalies()
        scenario_manager.activate_scenario("normal")
    elif action == "set_speed":
        vse_engine.set_speed(req.speed_multiplier)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown simulation action '{action}'")

    audit = AuditLog(
        user_id=current_user.id,
        action=f"SIMULATION_{action.upper()}",
        operator=current_user.username,
        details=f"Action: {action}, Speed: {req.speed_multiplier}x"
    )
    db.add(audit)
    db.commit()

    return {"success": True, "action": action, "speed": vse_engine.speed_multiplier}

@router.post("/anomaly")
def inject_anomaly(
    req: AnomalyInjectionRequest,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator", "water_operator"])),
    db: Session = Depends(get_db)
):
    """Injects a physical water or network anomaly."""
    vse_engine.inject_anomaly(
        anomaly_type=req.anomaly_type,
        target_id=req.target_id,
        intensity=req.intensity,
        duration_seconds=req.duration_seconds
    )
    audit = AuditLog(
        user_id=current_user.id,
        action="INJECT_ANOMALY",
        operator=current_user.username,
        details=f"Anomaly: {req.anomaly_type} on {req.target_id} (Intensity: {req.intensity})"
    )
    db.add(audit)
    db.commit()

    return {"success": True, "anomaly": req.dict()}

@router.post("/clear")
def clear_anomalies(
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator", "water_operator"])),
    db: Session = Depends(get_db)
):
    """Clears all active anomalies and returns to nominal operating conditions."""
    vse_engine.clear_all_anomalies()
    db.add(AuditLog(
        user_id=current_user.id,
        action="CLEAR_ANOMALIES",
        operator=current_user.username,
        details="All physical anomalies cleared by operator"
    ))
    db.commit()
    return {"success": True, "message_uz": "Barcha nosozliklar tozalandi", "message_ru": "Все аномалии очищены"}

@router.get("/scenarios", response_model=List[ScenarioOut])
def list_scenarios():
    """Returns available industrial scenarios."""
    return scenario_manager.get_all_scenarios()

@router.post("/scenarios/{scenario_id}/activate")
def activate_scenario(
    scenario_id: str,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator", "water_operator"])),
    db: Session = Depends(get_db)
):
    """Activates a specific industrial emergency or normal operation scenario."""
    try:
        scenario = scenario_manager.activate_scenario(scenario_id)
        db.add(AuditLog(
            user_id=current_user.id,
            action=f"ACTIVATE_SCENARIO_{scenario_id.upper()}",
            operator=current_user.username,
            details=f"Scenario '{scenario.get('name')}' activated by operator"
        ))
        db.commit()
        return {"success": True, "scenario": scenario}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.get("/audit")
def get_audit_trail(limit: int = 50, db: Session = Depends(get_db)):
    """Returns historical SCADA operator actions and system event audit log."""
    logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit).all()
    return logs

@router.get("/mqtt")
def get_simulated_mqtt_messages(limit: int = 30):
    """Returns live simulated MQTT broker payloads."""
    return {
        "enabled": mqtt_simulator.enabled,
        "is_connected_to_real_broker": mqtt_simulator.is_connected_to_real_broker,
        "messages": mqtt_simulator.get_recent_messages(limit)
    }

# ==============================================================================
# Virtual Water Meter Telemetry & Scenario Endpoints (STRICTLY NO HARDWARE)
# ==============================================================================

@router.get("/meters", response_model=List[VirtualMeterReadingOut])
def get_all_virtual_meters():
    """Returns telemetry from all software-based virtual smart water meters (STRICTLY NO HARDWARE)."""
    return virtual_meter_engine.get_all_meters()

@router.get("/meters/{meter_id}", response_model=VirtualMeterReadingOut)
def get_virtual_meter(meter_id: str):
    """Returns telemetry from a specific virtual water meter."""
    vm = virtual_meter_engine.get_meter(meter_id)
    if not vm:
        raise HTTPException(status_code=404, detail=f"Virtual meter '{meter_id}' not found.")
    return vm.get_reading()

@router.post("/meters/{meter_id}/scenario")
def set_meter_scenario(
    meter_id: str,
    req: VirtualMeterScenarioRequest,
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator", "water_operator"])),
    db: Session = Depends(get_db)
):
    """
    Applies an operating condition or anomaly to a virtual water meter:
    normal, continuous_flow, sudden_increase, pipe_leakage, pressure_drop, meter_failure.
    Pass 'ALL' as meter_id to apply to all meters.
    """
    try:
        virtual_meter_engine.set_meter_scenario(meter_id, req.scenario, req.intensity or 1.0)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db.add(AuditLog(
        user_id=current_user.id,
        action="VIRTUAL_METER_SCENARIO",
        operator=current_user.username,
        details=f"Meter: {meter_id}, Scenario: {req.scenario}, Intensity: {req.intensity}"
    ))
    db.commit()

    if meter_id == "ALL":
        return {
            "success": True,
            "meter_id": "ALL",
            "scenario": req.scenario,
            "meters_affected": len(virtual_meter_engine.meters)
        }
    return {"success": True, "meter": virtual_meter_engine.get_meter(meter_id).get_reading()}

@router.post("/meters/reset-scenarios")
def reset_all_meter_scenarios(
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator", "water_operator"])),
    db: Session = Depends(get_db)
):
    """Resets all virtual water meters back to normal operating conditions."""
    virtual_meter_engine.reset_all_scenarios()
    db.add(AuditLog(
        user_id=current_user.id,
        action="RESET_METER_SCENARIOS",
        operator=current_user.username,
        details="All virtual water meter scenarios reset to normal"
    ))
    db.commit()
    return {"success": True, "message": "All virtual water meters reset to normal."}

@router.post("/step")
def step_simulation(
    req: SimulationStepRequest,
    db: Session = Depends(get_db)
):
    """
    Advances simulation by the requested elapsed seconds (default 60s).
    If persist=True, automatically commits readings into SQLite database.
    """
    readings = virtual_meter_engine.step(seconds=req.seconds or 60.0)
    persisted_count = 0
    if req.persist:
        persisted_count = virtual_meter_engine.persist_to_db(db)

    return {
        "success": True,
        "seconds_advanced": req.seconds,
        "simulated_clock": f"{int(virtual_meter_engine.simulated_hour):02d}:{int((virtual_meter_engine.simulated_hour % 1) * 60):02d}",
        "simulated_hour": round(virtual_meter_engine.simulated_hour, 2),
        "tick": virtual_meter_engine.current_tick,
        "meters_stepped": len(readings),
        "persisted_readings": persisted_count,
        "is_paused": virtual_meter_engine.is_paused,
        "speed_multiplier": virtual_meter_engine.speed_multiplier
    }

@router.post("/persist")
def persist_readings(
    req: SimulationPersistRequest,
    db: Session = Depends(get_db)
):
    """Saves current virtual water meter readings into SQLite database."""
    count = virtual_meter_engine.persist_to_db(db, meter_ids=req.meter_ids)
    return {"success": True, "persisted_readings_count": count}

@router.post("/deterministic")
def configure_deterministic(req: DeterministicConfigRequest):
    """Configures reproducible deterministic PRNG for test scenarios."""
    if req.enabled:
        virtual_meter_engine.set_deterministic(req.seed or 42)
    else:
        virtual_meter_engine.set_non_deterministic()
    return {
        "success": True,
        "is_deterministic": virtual_meter_engine.is_deterministic,
        "seed": virtual_meter_engine.deterministic_seed
    }

@router.post("/sync-meters")
def sync_meters_from_db(db: Session = Depends(get_db)):
    """Synchronizes water meters registered in SQLite database with the virtual sensor engine."""
    synced = virtual_meter_engine.sync_from_db(db)
    return {
        "success": True,
        "synced_meters_count": synced,
        "total_active_virtual_meters": len(virtual_meter_engine.meters)
    }

@router.get("/engine-summary")
def get_virtual_sensor_engine_summary():
    """Returns aggregated physical state and statistics of the Virtual Water Sensor Engine."""
    return virtual_meter_engine.get_engine_state()
