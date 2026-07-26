from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime

class IncidentCreate(BaseModel):
    description: str = Field(..., description="The summary or description of the incident")
    environment: str = Field(..., description="The environment affected, e.g., Production, Staging, Development")

class Incident(BaseModel):
    id: str
    description: str
    environment: str
    category: Optional[str] = None
    priority: Optional[str] = None
    impact: Optional[str] = None
    assignment_group: Optional[str] = None
    status: str = "New"
    work_notes: str = ""
    resolution_steps: Optional[str] = None
    root_cause: Optional[str] = None
    linked_problem_id: Optional[str] = None
    linked_change_id: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)

class Problem(BaseModel):
    id: str
    description: str
    category: str
    status: str = "Open"
    work_notes: str = ""
    linked_incidents: List[str] = []
    created_at: datetime = Field(default_factory=datetime.now)

class ChangeRequest(BaseModel):
    id: str
    description: str
    category: str
    status: str = "Draft"
    planned_start: datetime
    planned_end: datetime
    risk_level: str = "Medium"
    priority: str = "Medium"
    linked_incident_id: str
    created_at: datetime = Field(default_factory=datetime.now)
