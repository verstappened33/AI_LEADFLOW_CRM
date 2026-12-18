"""Abstract execution adapter interface for Step 5."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.schemas.actions import AdapterExecutionResult, LeadActionRecord
from app.schemas.lead import CanonicalLead


class AdapterExecutionError(Exception):
    """Raised when an execution adapter fails cleanly before/without external side effects."""


class AdapterTimeoutError(AdapterExecutionError):
    """Raised when an execution adapter times out and external outcome is uncertain."""


class ActionExecutionAdapter(ABC):
    """Common interface for all action execution adapters."""

    @property
    @abstractmethod
    def adapter_name(self) -> str:
        """Unique identifier for this adapter."""

    @abstractmethod
    def execute(
        self,
        lead: CanonicalLead,
        action: LeadActionRecord,
    ) -> AdapterExecutionResult:
        """Execute an approved action and return a structured result."""
