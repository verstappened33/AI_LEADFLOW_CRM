"""Manual follow-up adapter (creates a simulated follow-up task, never sends externally)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.actions.adapters.base import ActionExecutionAdapter
from app.schemas.actions import AdapterExecutionResult, LeadActionRecord
from app.schemas.lead import CanonicalLead


class ManualFollowUpAdapter(ActionExecutionAdapter):
    """Records a manual follow-up task without sending any external message."""

    @property
    def adapter_name(self) -> str:
        return "manual_followup_adapter"

    def execute(
        self,
        lead: CanonicalLead,
        action: LeadActionRecord,
    ) -> AdapterExecutionResult:
        owner = action.action_payload.get("assignee") or "sales_queue"
        return AdapterExecutionResult(
            adapter_name=self.adapter_name,
            status="executed",
            execution_reference=f"manual_task_{uuid4().hex[:12]}",
            timestamp=datetime.now(timezone.utc),
            metadata={
                "lead_id": lead.lead_id,
                "lead_name": lead.name,
                "owner": owner,
                "priority": action.priority.value,
                "external_message_sent": False,
                "task_summary": f"Manual follow-up ({action.action_type.value}) for {lead.name}",
            },
        )
