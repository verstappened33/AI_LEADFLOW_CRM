"""Unit tests for lead normalization helpers and LeadNormalizer."""

from __future__ import annotations

from datetime import datetime, timezone

from app.schemas.instagram import InstagramLeadInput
from app.schemas.lead import LeadSource
from app.schemas.website import WebsiteLeadInput
from app.services.normalizer import LeadNormalizer, normalize_email, normalize_phone


def test_normalize_email_trims_and_lowercases() -> None:
    assert normalize_email("  Alex.Rivera@Example.COM  ") == "alex.rivera@example.com"
    assert normalize_email("   ") is None
    assert normalize_email(None) is None


def test_normalize_phone_strips_formatting_and_preserves_plus() -> None:
    assert normalize_phone("+1 (415) 555-0192") == "+14155550192"
    assert normalize_phone("415.555.0192") == "4155550192"
    assert normalize_phone("  ---  ") is None
    assert normalize_phone(None) is None


def test_normalize_instagram_uses_full_name_and_cleans_fields(
    normalizer: LeadNormalizer,
) -> None:
    payload = InstagramLeadInput(
        external_lead_id="  ig_lead_001  ",
        username="@alex_builds",
        full_name="  Alex   Rivera  ",
        email="  ALEX@Example.com ",
        phone="+1 (415) 555-0192",
        company="  Rivera   Studio ",
        message="  Looking for   automation help. ",
        ad_id="ad_42",
        campaign_name="Spring AI",
        form_id="form_9",
        created_time=datetime(2026, 5, 1, 10, 0, 0, tzinfo=timezone.utc),
    )

    canonical = normalizer.normalize_instagram(payload)

    assert canonical.lead_id
    assert canonical.source == LeadSource.INSTAGRAM
    assert canonical.name == "Alex Rivera"
    assert canonical.email == "alex@example.com"
    assert canonical.phone == "+14155550192"
    assert canonical.company == "Rivera Studio"
    assert canonical.message == "Looking for automation help."
    assert canonical.source_metadata["external_lead_id"] == "ig_lead_001"
    assert canonical.source_metadata["username"] == "alex_builds"
    assert canonical.source_metadata["ad_id"] == "ad_42"
    assert canonical.source_metadata["simulated_webhook"] is True
    assert canonical.created_at == datetime(2026, 5, 1, 10, 0, 0, tzinfo=timezone.utc)


def test_normalize_instagram_falls_back_to_username(normalizer: LeadNormalizer) -> None:
    payload = InstagramLeadInput(
        external_lead_id="ig_lead_002",
        username="@studio_ops",
        phone="415-555-0100",
    )

    canonical = normalizer.normalize_instagram(payload)

    assert canonical.name == "studio_ops"
    assert canonical.email is None
    assert canonical.phone == "4155550100"


def test_normalize_website_combines_first_and_last_name(normalizer: LeadNormalizer) -> None:
    payload = WebsiteLeadInput(
        submission_id="web_001",
        first_name="  Jamie ",
        last_name=" Chen  ",
        email="Jamie.Chen@Acme.io",
        phone="(212) 555-0144",
        company="Acme Inc",
        message="Requesting a demo",
        page_url="https://example.com/demo",
        utm_source="google",
        utm_campaign="b2b_q2",
    )

    canonical = normalizer.normalize_website(payload)

    assert canonical.source == LeadSource.WEBSITE
    assert canonical.name == "Jamie Chen"
    assert canonical.email == "jamie.chen@acme.io"
    assert canonical.phone == "2125550144"
    assert canonical.company == "Acme Inc"
    assert canonical.source_metadata["external_lead_id"] == "web_001"
    assert canonical.source_metadata["page_url"] == "https://example.com/demo"
    assert canonical.source_metadata["utm_source"] == "google"
    assert canonical.created_at.tzinfo == timezone.utc
