from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models.alarm import Alarm
from backend.app.schemas.alarm import AlarmOut, AlarmAcknowledgeRequest
from backend.app.services.alarm_engine import alarm_engine
from backend.app.api.auth import require_roles
from backend.app.models.user import User
from backend.app.api.websocket import manager

router = APIRouter(prefix="/api/alarms", tags=["Alarms & Events"])

@router.get("", response_model=List[AlarmOut])
def list_alarms(
    severity: Optional[str] = Query(None, description="critical, warning, info"),
    active_only: bool = Query(True, description="Only unresolved alarms"),
    db: Session = Depends(get_db)
):
    """Returns active alarms evaluated by the SCADA rule engine and database records."""
    # Run evaluation
    alarm_engine.evaluate_rules()

    query = db.query(Alarm)
    if active_only:
        query = query.filter(Alarm.is_resolved == False)
    if severity:
        query = query.filter(Alarm.severity == severity)

    db_alarms = query.order_by(Alarm.timestamp.desc()).limit(100).all()
    return db_alarms

@router.post("/{alarm_id}/acknowledge")
def acknowledge_alarm(
    alarm_id: int,
    req: AlarmAcknowledgeRequest = Body(default=AlarmAcknowledgeRequest()),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator", "water_operator"])),
    db: Session = Depends(get_db)
):
    """Marks an alarm as acknowledged by an operator."""
    op_name = req.operator if req.operator and req.operator != "OPERATOR_SCADA" else current_user.username
    success = alarm_engine.acknowledge_alarm(alarm_id, operator=op_name, note=req.note)
    if not success:
        raise HTTPException(status_code=404, detail=f"Alarm #{alarm_id} not found.")

    manager.broadcast_sync({
        "type": "alert_acknowledged",
        "alert_id": alarm_id,
        "alert_type": "scada_alarm",
        "operator": op_name,
        "note": req.note
    })

    return {"success": True, "message_uz": "Ogohlantirish tasdiqlandi", "message_ru": "Тревога подтверждена"}

@router.post("/auto-mitigate")
def execute_auto_mitigation(
    action_type: str = Body(..., embed=True, description="isolate_burst, backwash_quality, repair_network"),
    current_user: User = Depends(require_roles(["super_admin", "admin", "network_operator", "water_operator"]))
):
    """Triggers automated safety mitigation system."""
    res = alarm_engine.execute_auto_mitigation(action_type)
    return res
