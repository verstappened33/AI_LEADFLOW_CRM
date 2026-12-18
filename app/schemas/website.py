"""Input schema for website lead form payloads."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class WebsiteLeadInput(BaseModel):
    """Website contact or demo-request form payload."""

    submission_id: str = Field(
        ...,
        min_length=1,
        description="Unique website form submission identifier.",
        examples=["web_sub_12345"],
    )
    name: str | None = Field(
        default=None,
        description="Full name (optional if first_name/last_name are provided).",
        examples=["Alex Rivera"],
    )
    first_name: str | None = Field(default=None, description="Lead's first name.")
    last_name: str | None = Field(default=None, description="Lead's last name.")
    email: str | None = Field(
        default=None,
        description="Lead's email address.",
        examples=["alex.rivera@example.com"],
    )
    phone: str | None = Field(
        default=None,
        description="Lead's phone number.",
        examples=["415-555-0192"],
    )
    company: str | None = Field(
        default=None,
        description="Company name.",
        examples=["Rivera Studio"],
    )
    message: str | None = Field(
        default=None,
        description="Inquiry message from the website form.",
        examples=["We want to streamline our B2B lead routing."],
    )
    page_url: str | None = Field(default=None, description="URL of the page where the form was submitted.")
    utm_source: str | None = Field(default=None, description="UTM source parameter.")
    utm_medium: str | None = Field(default=None, description="UTM medium parameter.")
    utm_campaign: str | None = Field(default=None, description="UTM campaign parameter.")
    submitted_at: datetime | None = Field(
        default=None,
        description="Timestamp when the website form was submitted (ISO-8601).",
    )

    @field_validator("submission_id")
    @classmethod
    def validate_submission_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("submission_id must not be blank.")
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
    def validate_required_identity_and_contact(self) -> WebsiteLeadInput:
        has_name = bool(self.name and self.name.strip())
        has_first = bool(self.first_name and self.first_name.strip())
        has_last = bool(self.last_name and self.last_name.strip())
        if not (has_name or has_first or has_last):
            raise ValueError("Provide name, or first_name / last_name.")

        has_email = bool(self.email and self.email.strip())
        has_phone = bool(self.phone and self.phone.strip())
        if not has_email and not has_phone:
            raise ValueError("At least one contact method (email or phone) must be provided.")

        return self
