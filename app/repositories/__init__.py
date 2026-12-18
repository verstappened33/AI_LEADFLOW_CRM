"""Repository layer for lead, qualification, and event persistence."""

from app.repositories.base import LeadRepository
from app.repositories.exceptions import (
    DuplicateLeadError,
    RepositoryConfigurationError,
    RepositoryError,
)
from app.repositories.memory import InMemoryLeadRepository
from app.repositories.supabase import SupabaseLeadRepository

__all__ = [
    "DuplicateLeadError",
    "InMemoryLeadRepository",
    "LeadRepository",
    "RepositoryConfigurationError",
    "RepositoryError",
    "SupabaseLeadRepository",
]
