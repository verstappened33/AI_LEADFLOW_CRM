"""Domain exceptions for repository and database operations."""

from __future__ import annotations


class RepositoryError(Exception):
    """Base exception raised when a repository/database operation fails."""


class RepositoryConfigurationError(RepositoryError):
    """Raised when required database credentials or settings are missing."""


class DuplicateLeadError(RepositoryError):
    """Raised when a unique constraint (source, external_id) is violated on insert."""


class DuplicateActionError(RepositoryError):
    """Raised when an action idempotency_key already exists."""
