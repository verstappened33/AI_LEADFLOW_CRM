"""Schemas for persisted CRM events and qualification history records."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.qualification import LeadQualificationResult


class StoredQualificationRecord(LeadQualificationResult):
    """Persisted qualification record in lead_qualifications."""

    id: str = Field(..., description="Unique UUID for this qualification record.")
    lead_id: str = Field(..., description="Foreign key referencing leads.id.")
    created_at: datetime = Field(..., description="UTC timestamp when this qualification was stored.")


class LeadEventRecord(BaseModel):
    """Audit trail record stored in lead_events."""

    id: str = Field(..., description="Unique UUID for this event record.")
    lead_id: str = Field(..., description="Foreign key referencing leads.id.")
    event_type: str = Field(..., min_length=1, description="Event category (e.g., lead_created, lead_qualified).")
    event_data: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured JSON payload describing the event.",
    )
    created_at: datetime = Field(..., description="UTC timestamp when the event occurred.")
