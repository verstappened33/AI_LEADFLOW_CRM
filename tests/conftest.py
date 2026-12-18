"""Shared pytest fixtures for API and service tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_lead_intake_service
from app.main import create_app
from app.repositories.memory import InMemoryLeadRepository
from app.services.lead_intake import LeadIntakeService
from app.services.normalizer import LeadNormalizer


@pytest.fixture
def repository() -> InMemoryLeadRepository:
    """Provide a fresh in-memory repository for each test."""
    return InMemoryLeadRepository()


@pytest.fixture
def normalizer() -> LeadNormalizer:
    """Provide a LeadNormalizer instance."""
    return LeadNormalizer()


@pytest.fixture
def client(repository: InMemoryLeadRepository, normalizer: LeadNormalizer) -> TestClient:
    """Provide a FastAPI TestClient wired to an isolated in-memory repository."""
    app = create_app()
    service = LeadIntakeService(repository=repository, normalizer=normalizer)
    app.dependency_overrides[get_lead_intake_service] = lambda: service
    return TestClient(app)
