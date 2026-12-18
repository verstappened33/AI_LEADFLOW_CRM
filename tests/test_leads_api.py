"""Integration tests for Step 1 Lead Intake & Normalization API endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.repositories.memory import InMemoryLeadRepository


def test_instagram_lead_intake_valid_payload(
    client: TestClient,
    repository: InMemoryLeadRepository,
) -> None:
    payload = {
        "external_lead_id": "ig_lead_1001",
        "username": "@alex_builds",
        "full_name": "Alex Rivera",
        "email": "Alex.Rivera@Example.com",
        "phone": "+1 (415) 555-0192",
        "company": "Rivera Studio",
        "message": "Interested in lead automation.",
        "ad_id": "ad_77",
        "campaign_name": "Inbound Q4",
    }

    response = client.post("/api/v1/leads/instagram", json=payload)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "created"
    assert body["is_duplicate"] is False
    assert body["possible_matches"] == []

    lead = body["lead"]
    assert lead["source"] == "instagram"
    assert lead["name"] == "Alex Rivera"
    assert lead["email"] == "alex.rivera@example.com"
    assert lead["phone"] == "+14155550192"
    assert lead["company"] == "Rivera Studio"
    assert lead["source_metadata"]["external_lead_id"] == "ig_lead_1001"
    assert lead["source_metadata"]["simulated_webhook"] is True
    assert len(repository.list_all()) == 1


def test_website_lead_intake_valid_payload(
    client: TestClient,
    repository: InMemoryLeadRepository,
) -> None:
    payload = {
        "submission_id": "web_sub_5001",
        "first_name": "Priya",
        "last_name": "Nair",
        "email": "Priya@Northstar.io",
        "phone": "650-555-0188",
        "company": "Northstar Labs",
        "message": "Would love a walkthrough.",
        "page_url": "https://leadflow.example/contact",
        "utm_source": "linkedin",
    }

    response = client.post("/api/v1/leads/website", json=payload)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "created"
    assert body["is_duplicate"] is False
    assert body["possible_matches"] == []

    lead = body["lead"]
    assert lead["source"] == "website"
    assert lead["name"] == "Priya Nair"
    assert lead["email"] == "priya@northstar.io"
    assert lead["phone"] == "6505550188"
    assert lead["source_metadata"]["external_lead_id"] == "web_sub_5001"
    assert lead["source_metadata"]["utm_source"] == "linkedin"
    assert len(repository.list_all()) == 1


def test_invalid_instagram_payload_returns_422(client: TestClient) -> None:
    # Missing contact method (no email or phone) and missing external_lead_id
    response = client.post(
        "/api/v1/leads/instagram",
        json={"full_name": "Alex Rivera"},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "validation_error"
    assert "details" in body


def test_invalid_website_payload_bad_email_returns_422(client: TestClient) -> None:
    response = client.post(
        "/api/v1/leads/website",
        json={
            "submission_id": "web_bad_1",
            "name": "Alex Rivera",
            "email": "not-an-email",
        },
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "validation_error"


def test_exact_duplicate_detection_same_source_and_external_id(
    client: TestClient,
    repository: InMemoryLeadRepository,
) -> None:
    payload = {
        "external_lead_id": "ig_dup_001",
        "full_name": "Sam Patel",
        "email": "sam@example.com",
    }

    first = client.post("/api/v1/leads/instagram", json=payload)
    second = client.post("/api/v1/leads/instagram", json=payload)

    assert first.status_code == 201
    assert second.status_code == 200

    first_body = first.json()
    second_body = second.json()
    assert second_body["status"] == "duplicate"
    assert second_body["is_duplicate"] is True
    assert second_body["lead"]["lead_id"] == first_body["lead"]["lead_id"]
    # Exact duplicate must not create a second record
    assert len(repository.list_all()) == 1


def test_possible_match_by_normalized_email_does_not_auto_merge(
    client: TestClient,
    repository: InMemoryLeadRepository,
) -> None:
    ig_response = client.post(
        "/api/v1/leads/instagram",
        json={
            "external_lead_id": "ig_match_1",
            "full_name": "Jordan Lee",
            "email": "Jordan.Lee@Example.com",
        },
    )
    assert ig_response.status_code == 201
    ig_lead_id = ig_response.json()["lead"]["lead_id"]

    # Website submission with different external ID but same email (different casing/spaces)
    web_response = client.post(
        "/api/v1/leads/website",
        json={
            "submission_id": "web_match_1",
            "name": "Jordan L.",
            "email": "  jordan.lee@example.com ",
        },
    )
    assert web_response.status_code == 201
    web_body = web_response.json()
    assert web_body["status"] == "created_with_possible_matches"
    assert web_body["is_duplicate"] is False
    assert web_body["lead"]["lead_id"] != ig_lead_id
    assert web_body["possible_matches"] == [
        {
            "lead_id": ig_lead_id,
            "source": "instagram",
            "matched_on": ["email"],
        }
    ]
    # Both leads must remain separate (no auto-merge)
    assert len(repository.list_all()) == 2


def test_possible_match_by_normalized_phone_does_not_auto_merge(
    client: TestClient,
    repository: InMemoryLeadRepository,
) -> None:
    first = client.post(
        "/api/v1/leads/website",
        json={
            "submission_id": "web_phone_1",
            "name": "Taylor Kim",
            "phone": "+1 (415) 555-0199",
        },
    )
    assert first.status_code == 201
    first_id = first.json()["lead"]["lead_id"]

    second = client.post(
        "/api/v1/leads/instagram",
        json={
            "external_lead_id": "ig_phone_1",
            "username": "@taylork",
            "phone": "+14155550199",
        },
    )
    assert second.status_code == 201
    second_body = second.json()
    assert second_body["status"] == "created_with_possible_matches"
    assert second_body["is_duplicate"] is False
    assert second_body["possible_matches"] == [
        {
            "lead_id": first_id,
            "source": "website",
            "matched_on": ["phone"],
        }
    ]
    assert len(repository.list_all()) == 2


def test_health_endpoint_registered(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_swagger_docs_and_openapi_available(client: TestClient) -> None:
    docs_response = client.get("/docs")
    assert docs_response.status_code == 200
    assert "Swagger UI" in docs_response.text

    openapi_response = client.get("/openapi.json")
    assert openapi_response.status_code == 200
    paths = openapi_response.json()["paths"]
    assert "/api/v1/leads/instagram" in paths
    assert "/api/v1/leads/website" in paths
