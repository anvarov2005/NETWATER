import io
import csv
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models.telemetry import Telemetry
from backend.app.schemas.telemetry import DistrictWaterBalance
from backend.app.services.sensor_engine import vse_engine

router = APIRouter(prefix="/api/telemetry", tags=["Telemetry & Analytics"])

@router.get("/live")
def get_live_telemetry():
    """Returns current instant values across all sensors and meters."""
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "devices": vse_engine.devices_state
    }

@router.get("/history/{device_id}")
def get_device_history(device_id: str, limit: int = Query(30, ge=5, le=300)):
    """Returns recent time-series telemetry data points for live charts."""
    history = vse_engine.recent_telemetry_cache.get(device_id, [])
    return {
        "device_id": device_id,
        "points": history[-limit:]
    }

@router.get("/balance", response_model=DistrictWaterBalance)
def get_water_balance():
    """Returns real-time DMA district water balance and Non-Revenue Water (NRW) analysis."""
    bal = vse_engine.get_district_water_balance()
    return DistrictWaterBalance(
        total_inflow_m3h=bal["total_inflow_m3h"],
        total_outflow_m3h=bal["total_outflow_m3h"],
        net_storage_change_m3h=bal["net_storage_change_m3h"],
        estimated_loss_m3h=bal["estimated_loss_m3h"],
        loss_percentage=bal["loss_percentage"],
        average_system_pressure_bar=bal["average_system_pressure_bar"],
        active_meters_count=bal["active_meters_count"],
        active_alarms_count=bal["active_anomalies_count"]
    )

@router.get("/export")
def export_telemetry_csv(format: str = Query("csv", pattern="^(csv|json)$")):
    """Exports current device and telemetry records as CSV or JSON."""
    devices = vse_engine.get_all_devices()
    balance = vse_engine.get_district_water_balance()

    if format == "json":
        return {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "water_balance": balance,
            "devices": devices
        }

    # Generate CSV in-memory
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Device ID", "Name", "Device Type", "Zone", "Status",
        "Current Value", "Unit", "Min Threshold", "Max Threshold", "Updated At"
    ])
    for d in devices:
        writer.writerow([
            d.get("id"),
            d.get("name"),
            d.get("device_type"),
            d.get("zone"),
            d.get("status"),
            d.get("current_value"),
            d.get("unit"),
            d.get("min_threshold"),
            d.get("max_threshold"),
            datetime.now(timezone.utc).isoformat()
        ])

    csv_data = output.getvalue()
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=netwater_telemetry_export.csv"}
    )
