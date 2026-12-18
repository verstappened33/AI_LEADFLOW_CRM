"""Input schema for simulated Instagram webhook-style lead payloads."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InstagramLeadInput(BaseModel):
    """Simulated Instagram lead webhook payload.

    Note: This models a simulated Instagram webhook-style JSON payload
    rather than a live Meta/Instagram Graph API integration.
    """

    external_lead_id: str = Field(
        ...,
        min_length=1,
        description="Unique lead identifier from the simulated Instagram payload.",
        examples=["ig_lead_987654"],
    )
    username: str | None = Field(
        default=None,
        description="Instagram handle (with or without leading @).",
        examples=["@alex_builds"],
    )
    full_name: str | None = Field(
        default=None,
        description="Lead's full name as submitted on Instagram.",
        examples=["Alex Rivera"],
    )
    email: str | None = Field(
        default=None,
        description="Lead's email address.",
        examples=["Alex.Rivera@Example.com"],
    )
    phone: str | None = Field(
        default=None,
        description="Lead's phone number.",
        examples=["+1 (415) 555-0192"],
    )
    company: str | None = Field(
        default=None,
        description="Company or brand name.",
        examples=["Rivera Studio"],
    )
    message: str | None = Field(
        default=None,
        description="DM text or lead form inquiry message.",
        examples=["Interested in automating our inbound lead workflow."],
    )
    ad_id: str | None = Field(default=None, description="Simulated Instagram ad ID.")
    campaign_name: str | None = Field(default=None, description="Simulated campaign name.")
    form_id: str | None = Field(default=None, description="Simulated lead form ID.")
    created_time: datetime | None = Field(
        default=None,
        description="Timestamp from the simulated Instagram event (ISO-8601).",
    )

    @field_validator("external_lead_id")
    @classmethod
    def validate_external_lead_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("external_lead_id must not be blank.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned

    @model_validator(mode="after")
    def validate_required_identity_and_contact(self) -> InstagramLeadInput:
        has_name = bool(self.full_name and self.full_name.strip())
        has_username = bool(self.username and self.username.strip().lstrip("@"))
        if not has_name and not has_username:
            raise ValueError("Either full_name or username must be provided.")

        has_email = bool(self.email and self.email.strip())
        has_phone = bool(self.phone and self.phone.strip())
        if not has_email and not has_phone:
            raise ValueError("At least one contact method (email or phone) must be provided.")

        return self
