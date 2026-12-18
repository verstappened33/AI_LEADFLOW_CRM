"""Canonical lead schema and intake response models."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class LeadSource(str, Enum):
    """Supported lead intake sources."""

    INSTAGRAM = "instagram"
    WEBSITE = "website"


class CanonicalLead(BaseModel):
    """Normalized canonical representation of a lead across all sources."""

    lead_id: str = Field(..., description="Internal unique identifier (UUID4).")
    source: LeadSource = Field(..., description="Originating lead source.")
    name: str = Field(..., description="Normalized contact name.")
    email: str | None = Field(default=None, description="Normalized lowercase email address.")
    phone: str | None = Field(default=None, description="Normalized phone number.")
    company: str | None = Field(default=None, description="Normalized company name.")
    message: str | None = Field(default=None, description="Lead inquiry or comment text.")
    source_metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Source-specific metadata including external_lead_id.",
    )
    created_at: datetime = Field(..., description="UTC timestamp when the lead was created/received.")


class PossibleMatch(BaseModel):
    """Reference to an existing lead that may match on normalized email or phone."""

    lead_id: str = Field(..., description="ID of the existing potentially matching lead.")
    source: LeadSource = Field(..., description="Source of the existing lead.")
    matched_on: list[Literal["email", "phone"]] = Field(
        ...,
        description="Fields that matched between the incoming and existing lead.",
    )


class LeadIntakeResponse(BaseModel):
    """Standard response returned by lead intake endpoints."""

    status: Literal["created", "duplicate", "created_with_possible_matches"] = Field(
        ...,
        description="Outcome of the lead intake request.",
    )
    is_duplicate: bool = Field(
        ...,
        description="True when an exact duplicate (source + external_lead_id) was detected.",
    )
    lead: CanonicalLead = Field(..., description="The created or existing canonical lead.")
    possible_matches: list[PossibleMatch] = Field(
        default_factory=list,
        description="Existing leads matching on normalized email or phone (not auto-merged).",
    )
    message: str = Field(..., description="Human-readable summary of the intake result.")
