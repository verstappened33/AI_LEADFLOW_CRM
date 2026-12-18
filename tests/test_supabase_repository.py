"""Tests for Step 3: Persistent CRM Database (SupabaseLeadRepository & integration).

Uses a mocked Supabase client that enforces PostgreSQL-like unique constraints
on (source, external_id) and supports failure injection, so pytest runs without
requiring a live Supabase project.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.api.dependencies import (
    get_lead_intake_service,
    get_lead_qualification_service,
    get_lead_repository,
)
from app.llm.base import LLMProvider
from app.llm.exceptions import LLMProviderError
from app.main import create_app
from app.repositories.exceptions import (
    DuplicateLeadError,
    RepositoryConfigurationError,
    RepositoryError,
)
from app.repositories.supabase import SupabaseLeadRepository
from app.services.lead_intake import LeadIntakeService
from app.services.normalizer import LeadNormalizer
from app.services.qualification import LeadQualificationService


@dataclass
class _FakeResponse:
    data: list[dict[str, Any]]


class _FakePostgrestError(Exception):
    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


class _FakeQueryBuilder:
    def __init__(self, client: FakeSupabaseClient, table_name: str) -> None:
        self._client = client
        self._table_name = table_name
        self._op: str | None = None
        self._payload: dict[str, Any] | None = None
        self._filters: list[tuple[str, Any]] = []
        self._limit: int | None = None
        self._order_col: str | None = None
        self._order_desc: bool = False

    def insert(self, payload: dict[str, Any]) -> _FakeQueryBuilder:
        self._op = "insert"
        self._payload = dict(payload)
        return self

    def select(self, _columns: str = "*") -> _FakeQueryBuilder:
        self._op = "select"
        return self

    def eq(self, column: str, value: Any) -> _FakeQueryBuilder:
        self._filters.append((column, value))
        return self

    def limit(self, count: int) -> _FakeQueryBuilder:
        self._limit = count
        return self

    def order(self, column: str, desc: bool = False) -> _FakeQueryBuilder:
        self._order_col = column
        self._order_desc = desc
        return self

    def execute(self) -> _FakeResponse:
        if self._client.fail_with is not None:
            raise self._client.fail_with

        rows = self._client.tables[self._table_name]

        if self._op == "insert":
            assert self._payload is not None
            # Enforce PostgreSQL partial unique index on leads(source, external_id)
            if self._table_name == "leads" and self._payload.get("external_id") is not None:
                for existing in rows:
                    if (
                        existing.get("source") == self._payload.get("source")
                        and existing.get("external_id") == self._payload.get("external_id")
                    ):
                        raise _FakePostgrestError(
                            'duplicate key value violates unique constraint "uq_leads_source_external_id"',
                            code="23505",
                        )
            rows.append(dict(self._payload))
            return _FakeResponse(data=[dict(self._payload)])

        if self._op == "select":
            matched = [
                dict(row)
                for row in rows
                if all(row.get(col) == val for col, val in self._filters)
            ]
            if self._order_col is not None:
                matched.sort(
                    key=lambda r: str(r.get(self._order_col, "")),
                    reverse=self._order_desc,
                )
            if self._limit is not None:
                matched = matched[: self._limit]
            return _FakeResponse(data=matched)

        raise AssertionError(f"Unsupported operation: {self._op}")


class FakeSupabaseClient:
    """In-memory mock of the official Supabase Python client."""

    def __init__(self, *, fail_with: Exception | None = None) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "leads": [],
            "lead_qualifications": [],
            "lead_events": [],
        }
        self.fail_with = fail_with

    def table(self, name: str) -> _FakeQueryBuilder:
        return _FakeQueryBuilder(self, name)


class _MockLLMProvider(LLMProvider):
    def __init__(
        self,
        *,
        response_dict: dict[str, Any] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._response_dict = response_dict
        self._error = error

    def generate_structured_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
    ) -> str:
        if self._error is not None:
            raise self._error
        assert self._response_dict is not None
        return json.dumps(self._response_dict)


def _build_client(
    fake_supabase: FakeSupabaseClient,
    llm_provider: LLMProvider | None = None,
) -> tuple[TestClient, SupabaseLeadRepository]:
    repo = SupabaseLeadRepository(client=fake_supabase)
    app = create_app()
    intake_service = LeadIntakeService(repository=repo, normalizer=LeadNormalizer())
    app.dependency_overrides[get_lead_repository] = lambda: repo
    app.dependency_overrides[get_lead_intake_service] = lambda: intake_service
    if llm_provider is not None:
        qual_service = LeadQualificationService(llm_provider=llm_provider)
        app.dependency_overrides[get_lead_qualification_service] = lambda: qual_service
    return TestClient(app), repo


def test_supabase_lead_persistence_retrieval_and_event_creation() -> None:
    fake = FakeSupabaseClient()
    client, repo = _build_client(fake)

    resp = client.post(
        "/api/v1/leads/website",
        json={
            "submission_id": "web_sb_001",
            "name": "Alex Rivera",
            "email": "Alex@Rivera.io",
            "phone": "+1 (415) 555-0100",
            "company": "Rivera Studio",
            "message": "We need CRM automation by next month.",
        },
    )
    assert resp.status_code == 201
    lead_id = resp.json()["lead"]["lead_id"]

    # Retrieved from persistent table
    stored = repo.get_by_id(lead_id)
    assert stored is not None
    assert stored.email == "alex@rivera.io"
    assert stored.phone == "+14155550100"
    assert len(fake.tables["leads"]) == 1

    # Audit event recorded
    events = repo.list_events(lead_id)
    assert len(events) == 1
    assert events[0].event_type == "lead_created"


def test_supabase_exact_duplicate_and_concurrent_unique_constraint() -> None:
    fake = FakeSupabaseClient()
    client, repo = _build_client(fake)

    payload = {
        "external_lead_id": "ig_sb_dup_1",
        "full_name": "Sam Patel",
        "email": "sam@example.com",
    }
    first = client.post("/api/v1/leads/instagram", json=payload)
    second = client.post("/api/v1/leads/instagram", json=payload)

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["status"] == "duplicate"
    assert len(fake.tables["leads"]) == 1

    # Direct concurrent insert into repository triggers DuplicateLeadError (PostgreSQL 23505)
    stored_lead = repo.get_by_id(first.json()["lead"]["lead_id"])
    assert stored_lead is not None
    with pytest.raises(DuplicateLeadError):
        repo.save(stored_lead)

    # Duplicate event logged
    events = repo.list_events(stored_lead.lead_id)
    assert [e.event_type for e in events] == ["lead_created", "lead_duplicate_detected"]


def test_supabase_possible_matches_email_and_phone_without_auto_merge() -> None:
    fake = FakeSupabaseClient()
    client, repo = _build_client(fake)

    first = client.post(
        "/api/v1/leads/instagram",
        json={
            "external_lead_id": "ig_sb_m1",
            "full_name": "Jordan Lee",
            "email": "jordan@example.com",
            "phone": "+1 415 555 0199",
        },
    )
    assert first.status_code == 201
    first_id = first.json()["lead"]["lead_id"]

    second = client.post(
        "/api/v1/leads/website",
        json={
            "submission_id": "web_sb_m1",
            "name": "Jordan L.",
            "email": "JORDAN@EXAMPLE.COM",
            "phone": "+14155550199",
        },
    )
    assert second.status_code == 201
    body = second.json()
    assert body["status"] == "created_with_possible_matches"
    assert body["possible_matches"] == [
        {
            "lead_id": first_id,
            "source": "instagram",
            "matched_on": ["email", "phone"],
        }
    ]
    assert len(fake.tables["leads"]) == 2
    events = repo.list_events(body["lead"]["lead_id"])
    assert events[0].event_type == "lead_created_with_possible_matches"


def test_supabase_qualification_persistence_and_requalification_history() -> None:
    fake = FakeSupabaseClient()
    llm = _MockLLMProvider(
        response_dict={
            "intent": "high",
            "budget": 30000,
            "currency": "USD",
            "timeline": {
                "raw_text": "next month",
                "timeframe_category": "within_months",
                "target_date": None,
            },
            "urgency": "high",
            "company_size": 50,
            "industry": "SaaS",
            "requirements": ["lead automation"],
            "decision_maker_likelihood": "high",
            "pain_points": ["manual triage"],
            "missing_information": [],
            "confidence": 0.9,
            "evidence": [
                {"field": "budget", "quote": "$30,000 budget"},
                {"field": "timeline", "quote": "next month"},
            ],
            "reasoning": "Explicit budget and timeline.",
        }
    )
    client, repo = _build_client(fake, llm_provider=llm)

    intake = client.post(
        "/api/v1/leads/website",
        json={
            "submission_id": "web_sb_q1",
            "name": "Priya Nair",
            "email": "priya@northstar.io",
            "message": "We have a $30,000 budget and want lead automation next month.",
        },
    )
    lead_id = intake.json()["lead"]["lead_id"]
    original_lead_row = dict(fake.tables["leads"][0])

    # Run qualification twice to verify requalification history is preserved
    q1 = client.post(f"/api/v1/leads/{lead_id}/qualify")
    q2 = client.post(f"/api/v1/leads/{lead_id}/qualify")
    assert q1.status_code == 200
    assert q2.status_code == 200

    history = repo.list_qualifications(lead_id)
    assert len(history) == 2
    assert history[0].id != history[1].id
    assert history[0].qualification_status == "success"
    # Original lead row untouched
    assert fake.tables["leads"][0] == original_lead_row

    events = repo.list_events(lead_id)
    assert [e.event_type for e in events] == [
        "lead_created",
        "lead_qualified",
        "lead_qualified",
    ]


def test_supabase_provider_failure_does_not_store_qualification() -> None:
    fake = FakeSupabaseClient()
    llm = _MockLLMProvider(error=LLMProviderError("Gemini 500"))
    client, repo = _build_client(fake, llm_provider=llm)

    intake = client.post(
        "/api/v1/leads/website",
        json={
            "submission_id": "web_sb_fail1",
            "name": "Taylor Kim",
            "email": "taylor@example.com",
            "message": "Need help with automation.",
        },
    )
    lead_id = intake.json()["lead"]["lead_id"]

    resp = client.post(f"/api/v1/leads/{lead_id}/qualify")
    assert resp.status_code == 502
    assert repo.list_qualifications(lead_id) == []
    events = repo.list_events(lead_id)
    assert [e.event_type for e in events] == ["lead_created", "lead_qualification_failed"]


def test_supabase_missing_lead_retrieval_returns_404() -> None:
    fake = FakeSupabaseClient()
    client, repo = _build_client(fake, llm_provider=_MockLLMProvider(response_dict={}))

    assert repo.get_by_id("00000000-0000-0000-0000-000000000000") is None
    resp = client.post("/api/v1/leads/00000000-0000-0000-0000-000000000000/qualify")
    assert resp.status_code == 404


def test_supabase_database_outage_returns_503_without_leaking_secrets() -> None:
    fake = FakeSupabaseClient(fail_with=RuntimeError("connection refused to postgres"))
    client, _ = _build_client(fake)

    resp = client.post(
        "/api/v1/leads/website",
        json={
            "submission_id": "web_sb_outage1",
            "name": "Alex Rivera",
            "email": "alex@example.com",
        },
    )
    assert resp.status_code == 503
    body = resp.json()
    assert body["error"] == "database_unavailable"
    assert "service_role" not in body["message"].lower()


def test_supabase_missing_credentials_raises_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    repo = SupabaseLeadRepository()
    with pytest.raises(RepositoryConfigurationError):
        repo.list_all()
