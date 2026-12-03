from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict

class AlarmBase(BaseModel):
    device_id: Optional[str] = None
    node_id: Optional[str] = None
    code: str
    title_uz: str
    title_ru: str
    description_uz: Optional[str] = None
    description_ru: Optional[str] = None
    severity: str = Field(default="warning", description="critical, warning, info")
    category: str = Field(default="hydraulic", description="hydraulic, quality, network, equipment")

class AlarmCreate(AlarmBase):
    pass

class AlarmOut(AlarmBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    is_acknowledged: bool
    is_resolved: bool
    timestamp: datetime
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None

class AlarmAcknowledgeRequest(BaseModel):
    operator: Optional[str] = "OPERATOR_1"
    note: Optional[str] = None
