"""Email draft adapter (generates a draft only; NEVER sends an email)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.actions.adapters.base import ActionExecutionAdapter
from app.schemas.actions import AdapterExecutionResult, LeadActionRecord
from app.schemas.lead import CanonicalLead


class EmailDraftAdapter(ActionExecutionAdapter):
    """Creates a structured email draft without sending any external email."""

    @property
    def adapter_name(self) -> str:
        return "email_draft_adapter"

    def execute(
        self,
        lead: CanonicalLead,
        action: LeadActionRecord,
    ) -> AdapterExecutionResult:
        subject = f"Following up on your inquiry, {lead.name}"
        body = (
            f"Hi {lead.name},\n\n"
            "Thank you for reaching out. Our team has reviewed your inquiry and would "
            "love to schedule a brief conversation to understand your goals.\n\n"
            "Best regards,\nSales Team"
        )
        return AdapterExecutionResult(
            adapter_name=self.adapter_name,
            status="executed",
            execution_reference=f"email_draft_{uuid4().hex[:12]}",
            timestamp=datetime.now(timezone.utc),
            metadata={
                "draft_only": True,
                "email_sent": False,
                "recipient": lead.email,
                "subject": subject,
                "body_preview": body,
            },
        )
