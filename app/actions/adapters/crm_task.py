"""CRM task simulation adapter (creates a simulated CRM task without live CRM calls)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.actions.adapters.base import ActionExecutionAdapter
from app.schemas.actions import AdapterExecutionResult, LeadActionRecord
from app.schemas.lead import CanonicalLead


class CRMTaskAdapter(ActionExecutionAdapter):
    """Simulates creating a CRM task for the sales or review team."""

    @property
    def adapter_name(self) -> str:
        return "crm_task_adapter"

    def execute(
        self,
        lead: CanonicalLead,
        action: LeadActionRecord,
    ) -> AdapterExecutionResult:
        return AdapterExecutionResult(
            adapter_name=self.adapter_name,
            status="executed",
            execution_reference=f"crm_task_{uuid4().hex[:12]}",
            timestamp=datetime.now(timezone.utc),
            metadata={
                "simulated_crm": True,
                "lead_id": lead.lead_id,
                "company": lead.company,
                "action_type": action.action_type.value,
                "priority": action.priority.value,
                "external_message_sent": False,
            },
        )
