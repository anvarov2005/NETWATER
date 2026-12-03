"""
NETWATER Smart Water Monitoring API Router
Endpoints providing:
- Total building water consumption & telemetry
- Individual apartment consumption & meter status
- Hourly, daily, weekly, and monthly consumption statistics for Chart.js
- Multi-apartment comparative analysis
- Comprehensive time-series meter history
- CSV and authentic Excel (.xlsx) exports
- Interactive simulation execution & anomaly controls
"""
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.services.water_monitoring_service import water_monitoring_service
from backend.app.services.sensor_engine import virtual_meter_engine
from backend.app.models.audit import AuditLog
from backend.app.api.auth import require_roles
from backend.app.models.user import User

router = APIRouter(prefix="/api/water-monitoring", tags=["Smart Water Monitoring"])


class SimulationControlAction(BaseModel):
    action: str = Field(..., description="start, pause, resume, reset, set_speed, step")
    speed_multiplier: Optional[float] = Field(default=1.0, ge=0.1, le=100.0)
    seconds: Optional[float] = Field(default=60.0, ge=0.1, le=86400.0)
    persist: Optional[bool] = Field(default=False)


class MeterScenarioAction(BaseModel):
    scenario: str = Field(..., description="normal, continuous_flow, sudden_increase, pipe_leakage, pressure_drop, meter_failure")
    intensity: Optional[float] = Field(default=1.0, ge=0.1, le=10.0)


@router.get("/overview")
def get_building_water_overview(
    building_id: str = Query("BLD-01", description="Building ID (e.g. BLD-01)"),
    start_date: Optional[str] = Query(None, description="Start date ISO string"),
    end_date: Optional[str] = Query(None, description="End date ISO string"),
    db: Session = Depends(get_db)
):
    """
    Returns full building water consumption, real-time telemetry, simulated hydraulic metrics,
    and individual apartment meter states. All information comes from backend & SQLite database.
    """
    return water_monitoring_service.get_building_overview(
        db=db,
        building_id=building_id,
        start_date=start_date,
        end_date=end_date
    )


@router.get("/statistics")
def get_consumption_statistics(
    building_id: str = Query("BLD-01"),
    meter_id: Optional[str] = Query(None),
    period: str = Query("daily", description="hourly, daily, weekly, monthly"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Returns historical and real-time consumption statistics (hourly, daily, weekly, monthly)
    formatted specifically for interactive Chart.js graphs.
    """
    return water_monitoring_service.get_consumption_statistics(
        db=db,
        building_id=building_id,
        meter_id=meter_id,
        period=period,
        start_date=start_date,
        end_date=end_date
    )


@router.get("/compare")
def compare_apartments(
    building_id: str = Query("BLD-01"),
    apartment_ids: Optional[str] = Query(None, description="Comma-separated apartment numbers, e.g. 101,102,201"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Performs multi-apartment consumption and flow rate comparative analysis with Chart.js datasets.
    """
    apt_list = [a.strip() for a in apartment_ids.split(",") if a.strip()] if apartment_ids else None
    return water_monitoring_service.get_apartment_comparison(
        db=db,
        building_id=building_id,
        apartment_ids=apt_list,
        start_date=start_date,
        end_date=end_date
    )


@router.get("/meters/{meter_id}/history")
def get_meter_telemetry_history(
    meter_id: str,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    limit: int = Query(60, ge=5, le=500),
    db: Session = Depends(get_db)
):
    """
    Returns full time-series reading history for a single meter with Chart.js datasets.
    """
    return water_monitoring_service.get_meter_history(
        db=db,
        meter_id=meter_id,
        start_date=start_date,
        end_date=end_date,
        limit=limit
    )


@router.get("/export")
def export_monitoring_data(
    format: str = Query("csv", description="csv or excel"),
    building_id: str = Query("BLD-01"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """
    Exports building & apartment monitoring data to CSV or authentic Excel (.xlsx) spreadsheet.
    """
    file_bytes, media_type, filename = water_monitoring_service.export_monitoring_data(
        db=db,
        export_format=format,
        building_id=building_id,
        start_date=start_date,
        end_date=end_date
    )

    return Response(
        content=file_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.post("/simulation/control")
def control_simulation(
    action_data: SimulationControlAction,
    db: Session = Depends(get_db)
):
    """
    Operator control for the Virtual Water Sensor Engine:
    start, pause, resume, reset, set_speed, step.
    """
    act = action_data.action.lower()
    if act == "start":
        virtual_meter_engine.is_running = True
        virtual_meter_engine.resume()
    elif act == "pause":
        virtual_meter_engine.pause()
    elif act == "resume":
        virtual_meter_engine.resume()
    elif act == "reset":
        virtual_meter_engine.reset_simulation()
    elif act == "set_speed":
        virtual_meter_engine.set_speed(action_data.speed_multiplier or 1.0)
    elif act == "step":
        virtual_meter_engine.step(seconds=action_data.seconds or 60.0)
        if action_data.persist:
            virtual_meter_engine.persist_to_db(db)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown simulation action '{act}'")

    return {
        "success": True,
        "action": act,
        "is_running": virtual_meter_engine.is_running,
        "is_paused": virtual_meter_engine.is_paused,
        "speed_multiplier": virtual_meter_engine.speed_multiplier,
        "simulated_clock": f"{int(virtual_meter_engine.simulated_hour):02d}:{int((virtual_meter_engine.simulated_hour % 1) * 60):02d}",
        "simulated_hour": round(virtual_meter_engine.simulated_hour, 2),
        "current_tick": virtual_meter_engine.current_tick
    }


@router.post("/meters/{meter_id}/scenario")
def set_meter_anomaly_scenario(
    meter_id: str,
    action_data: MeterScenarioAction,
    db: Session = Depends(get_db)
):
    """
    Applies operating condition or physical anomaly to virtual meter (or 'ALL').
    Scenarios: normal, continuous_flow, sudden_increase, pipe_leakage, pressure_drop, meter_failure.
    """
    try:
        virtual_meter_engine.set_meter_scenario(meter_id, action_data.scenario, action_data.intensity or 1.0)
        return {
            "success": True,
            "meter_id": meter_id,
            "scenario": action_data.scenario,
            "intensity": action_data.intensity
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
