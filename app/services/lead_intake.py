"""Lead intake service handling normalization, deduplication, persistence, and audit events."""

from __future__ import annotations

from typing import Literal

from app.repositories.base import LeadRepository
from app.repositories.exceptions import DuplicateLeadError
from app.schemas.instagram import InstagramLeadInput
from app.schemas.lead import (
    CanonicalLead,
    LeadIntakeResponse,
    PossibleMatch,
)
from app.schemas.website import WebsiteLeadInput
from app.services.normalizer import LeadNormalizer


class LeadIntakeService:
    """Orchestrates lead normalization, exact dedup, possible-match detection, and event logging."""

    def __init__(self, repository: LeadRepository, normalizer: LeadNormalizer) -> None:
        self._repository = repository
        self._normalizer = normalizer

    def ingest_instagram(self, payload: InstagramLeadInput) -> LeadIntakeResponse:
        """Normalize and ingest a simulated Instagram lead."""
        canonical = self._normalizer.normalize_instagram(payload)
        return self._ingest_canonical(canonical)

    def ingest_website(self, payload: WebsiteLeadInput) -> LeadIntakeResponse:
        """Normalize and ingest a website lead."""
        canonical = self._normalizer.normalize_website(payload)
        return self._ingest_canonical(canonical)

    def _ingest_canonical(self, lead: CanonicalLead) -> LeadIntakeResponse:
        external_lead_id = str(lead.source_metadata.get("external_lead_id", ""))

        # 1. Exact duplicate check: same source + same external_lead_id
        if external_lead_id:
            existing = self._repository.get_by_source_and_external_id(
                source=lead.source,
                external_lead_id=external_lead_id,
            )
            if existing is not None:
                return self._build_duplicate_response(existing, external_lead_id)

        # 2. Possible match detection (normalized email or phone) without auto-merging
        possible_matches = self._find_possible_matches(lead)

        # 3. Persist the new lead independently; handle concurrent unique-constraint races atomically
        try:
            saved_lead = self._repository.save(lead)
        except DuplicateLeadError:
            if external_lead_id:
                existing = self._repository.get_by_source_and_external_id(
                    source=lead.source,
                    external_lead_id=external_lead_id,
                )
                if existing is not None:
                    return self._build_duplicate_response(existing, external_lead_id)
            raise

        if possible_matches:
            self._repository.record_event(
                lead_id=saved_lead.lead_id,
                event_type="lead_created_with_possible_matches",
                event_data={
                    "source": saved_lead.source.value,
                    "possible_matches": [m.model_dump(mode="json") for m in possible_matches],
                },
            )
            return LeadIntakeResponse(
                status="created_with_possible_matches",
                is_duplicate=False,
                lead=saved_lead,
                possible_matches=possible_matches,
                message=(
                    f"Lead created with {len(possible_matches)} possible match(es) "
                    "detected; not automatically merged."
                ),
            )

        self._repository.record_event(
            lead_id=saved_lead.lead_id,
            event_type="lead_created",
            event_data={"source": saved_lead.source.value},
        )
        return LeadIntakeResponse(
            status="created",
            is_duplicate=False,
            lead=saved_lead,
            possible_matches=[],
            message="Lead normalized and stored successfully.",
        )

    def _build_duplicate_response(
        self,
        existing: CanonicalLead,
        external_lead_id: str,
    ) -> LeadIntakeResponse:
        self._repository.record_event(
            lead_id=existing.lead_id,
            event_type="lead_duplicate_detected",
            event_data={
                "source": existing.source.value,
                "external_lead_id": external_lead_id,
            },
        )
        return LeadIntakeResponse(
            status="duplicate",
            is_duplicate=True,
            lead=existing,
            possible_matches=[],
            message=(
                f"Exact duplicate detected for source '{existing.source.value}' "
                f"and external_lead_id '{external_lead_id}'."
            ),
        )

    def _find_possible_matches(self, lead: CanonicalLead) -> list[PossibleMatch]:
        matches_by_id: dict[str, tuple[CanonicalLead, list[Literal["email", "phone"]]]] = {}

        if lead.email:
            for existing in self._repository.find_by_normalized_email(lead.email):
                entry = matches_by_id.setdefault(existing.lead_id, (existing, []))
                if "email" not in entry[1]:
                    entry[1].append("email")

        if lead.phone:
            for existing in self._repository.find_by_normalized_phone(lead.phone):
                entry = matches_by_id.setdefault(existing.lead_id, (existing, []))
                if "phone" not in entry[1]:
                    entry[1].append("phone")

        return [
            PossibleMatch(
                lead_id=existing.lead_id,
                source=existing.source,
                matched_on=fields,
            )
            for existing, fields in matches_by_id.values()
        ]
