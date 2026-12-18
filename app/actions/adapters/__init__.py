"""Execution adapter implementations."""

from app.actions.adapters.base import (
    ActionExecutionAdapter,
    AdapterExecutionError,
    AdapterTimeoutError,
)
from app.actions.adapters.crm_task import CRMTaskAdapter
from app.actions.adapters.email_draft import EmailDraftAdapter
from app.actions.adapters.manual_followup import ManualFollowUpAdapter

__all__ = [
    "ActionExecutionAdapter",
    "AdapterExecutionError",
    "AdapterTimeoutError",
    "CRMTaskAdapter",
    "EmailDraftAdapter",
    "ManualFollowUpAdapter",
]
