"""Normalization service converting source-specific payloads to CanonicalLead."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from uuid import uuid4

from app.schemas.instagram import InstagramLeadInput
from app.schemas.lead import CanonicalLead, LeadSource
from app.schemas.website import WebsiteLeadInput

_WHITESPACE_RE = re.compile(r"\s+")
_NON_DIGIT_RE = re.compile(r"\D+")


def _clean_text(value: str | None) -> str | None:
    """Strip and collapse internal whitespace; return None for blank strings."""
    if value is None:
        return None
    cleaned = _WHITESPACE_RE.sub(" ", value).strip()
    return cleaned or None


def normalize_email(email: str | None) -> str | None:
    """Normalize an email address to trimmed lowercase."""
    cleaned = _clean_text(email)
    return cleaned.lower() if cleaned else None


def normalize_phone(phone: str | None) -> str | None:
    """Normalize a phone number to a canonical digit/E.164-like string.

    - Strips spaces, dashes, parentheses, and dots.
    - Preserves a leading '+' if present.
    - Returns None if no digits remain.
    """
    if phone is None:
        return None
    stripped = phone.strip()
    if not stripped:
        return None
    has_plus = stripped.startswith("+")
    digits = _NON_DIGIT_RE.sub("", stripped)
    if not digits:
        return None
    return f"+{digits}" if has_plus else digits


def _to_utc(dt: datetime | None) -> datetime:
    """Convert a datetime to UTC, defaulting to current UTC time if None."""
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class LeadNormalizer:
    """Converts source-specific lead payloads into the CanonicalLead schema."""

    def normalize_instagram(self, payload: InstagramLeadInput) -> CanonicalLead:
        """Convert a simulated Instagram lead payload into a CanonicalLead."""
        full_name = _clean_text(payload.full_name)
        username = _clean_text(payload.username)
        clean_username = username.lstrip("@") if username else None
        resolved_name = full_name or clean_username or "Unknown"

        metadata = {
            "external_lead_id": payload.external_lead_id,
            "username": clean_username,
            "ad_id": _clean_text(payload.ad_id),
            "campaign_name": _clean_text(payload.campaign_name),
            "form_id": _clean_text(payload.form_id),
            "simulated_webhook": True,
        }
        # Remove None values for cleaner metadata payloads
        source_metadata = {k: v for k, v in metadata.items() if v is not None}

        return CanonicalLead(
            lead_id=str(uuid4()),
            source=LeadSource.INSTAGRAM,
            name=resolved_name,
            email=normalize_email(payload.email),
            phone=normalize_phone(payload.phone),
            company=_clean_text(payload.company),
            message=_clean_text(payload.message),
            source_metadata=source_metadata,
            created_at=_to_utc(payload.created_time),
        )

    def normalize_website(self, payload: WebsiteLeadInput) -> CanonicalLead:
        """Convert a website form payload into a CanonicalLead."""
        direct_name = _clean_text(payload.name)
        if direct_name:
            resolved_name = direct_name
        else:
            parts = [
                part
                for part in (_clean_text(payload.first_name), _clean_text(payload.last_name))
                if part
            ]
            resolved_name = " ".join(parts) if parts else "Unknown"

        metadata = {
            "external_lead_id": payload.submission_id,
            "page_url": _clean_text(payload.page_url),
            "utm_source": _clean_text(payload.utm_source),
            "utm_medium": _clean_text(payload.utm_medium),
            "utm_campaign": _clean_text(payload.utm_campaign),
        }
        source_metadata = {k: v for k, v in metadata.items() if v is not None}

        return CanonicalLead(
            lead_id=str(uuid4()),
            source=LeadSource.WEBSITE,
            name=resolved_name,
            email=normalize_email(payload.email),
            phone=normalize_phone(payload.phone),
            company=_clean_text(payload.company),
            message=_clean_text(payload.message),
            source_metadata=source_metadata,
            created_at=_to_utc(payload.submitted_at),
        )
