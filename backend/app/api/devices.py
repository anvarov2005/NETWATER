from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models.device import Device
from backend.app.models.audit import AuditLog
from backend.app.schemas.device import DeviceOut, DeviceCreate, DeviceControlAction
from backend.app.services.sensor_engine import vse_engine
from backend.app.api.auth import require_roles
from backend.app.models.user import User

router = APIRouter(prefix="/api/devices", tags=["Devices & Sensors"])

@router.get("", response_model=List[DeviceOut])
def list_devices(
    device_type: Optional[str] = Query(None, description="Filter by device_type"),
    zone: Optional[str] = Query(None, description="Filter by zone"),
    db: Session = Depends(get_db)
):
    """Returns all simulated water meters, sensors, valves, and pumps with real-time state."""
    live_devices = vse_engine.get_all_devices()
    result = []
    for d in live_devices:
        if device_type and d["device_type"] != device_type:
            continue
        if zone and d["zone"] != zone:
            continue
        
        # Merge live values
        result.append(DeviceOut(
            id=d["id"],
            name=d["name"],
            name_uz=d.get("name_uz"),
            name_ru=d.get("name_ru"),
            device_type=d["device_type"],
            zone=d["zone"],
            status=d.get("status", "online"),
            is_active=True,
            current_value=d.get("current_value", 0.0),
            target_value=d.get("target_value", 0.0),
            unit=d.get("unit", ""),
            min_threshold=d.get("min_threshold", 0.0),
            max_threshold=d.get("max_threshold", 100.0),
            state_meta=None,
            created_at=d.get("created_at") or "2026-11-11T00:00:00Z",
            updated_at=d.get("updated_at") or "2026-11-11T00:00:00Z",
            meta_dict=d
        ))
    return result

@router.get("/{device_id}", response_model=DeviceOut)
def get_device(device_id: str):
    dev = vse_engine.get_device(device_id)
    if not dev:
        raise HTTPException(status_code=404, detail=f"Device '{device_id}' not found.")
    return DeviceOut(
        id=dev["id"],
        name=dev["name"],
        name_uz=dev.get("name_uz"),
        name_ru=dev.get("name_ru"),
        device_type=dev["device_type"],
        zone=dev["zone"],
        status=dev.get("status", "online"),
        is_active=True,
        current_value=dev.get("current_value", 0.0),
        target_value=dev.get("target_value", 0.0),
        unit=dev.get("unit", ""),
        min_threshold=dev.get("min_threshold", 0.0),
        max_threshold=dev.get("max_threshold", 100.0),
        created_at=dev.get("created_at") or "2026-11-11T00:00:00Z",
        updated_at=dev.get("updated_at") or "2026-11-11T00:00:00Z",
        meta_dict=dev
    )

@router.post("/{device_id}/control")
def control_device(
    device_id: str,
    action_data: DeviceControlAction,
    current_user: User = Depends(require_roles(["super_admin", "admin", "water_operator"])),
    db: Session = Depends(get_db)
):
    """Executes manual operator command (actuating valve, running pump, calibrating sensor)."""
    try:
        updated = vse_engine.set_device_control(device_id, action_data.action, action_data.value)
        # Log to audit trail with authentic operator name
        audit = AuditLog(
            user_id=current_user.id,
            action=f"CONTROL_{action_data.action.upper()}",
            operator=current_user.username,
            details=f"Device {device_id} command: {action_data.action} (Val: {action_data.value}). Reason: {action_data.reason}"
        )
        db.add(audit)
        db.commit()
        return {"success": True, "device": updated}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
