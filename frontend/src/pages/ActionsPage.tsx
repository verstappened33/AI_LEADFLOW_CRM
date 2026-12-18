import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Play, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ActionStatusBadge } from "../components/Badges";
import { api } from "../services/api";
import type { ActionStatus } from "../types/api";

export function ActionsPage() {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<ActionStatus | "">("");
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data: pending, isLoading: loadingPending } = useQuery({
    queryKey: ["actions", "pending"],
    queryFn: api.listPendingActions,
  });

  const { data: allActions, isLoading: loadingAll } = useQuery({
    queryKey: ["actions", "all", statusFilter],
    queryFn: () => api.listAllActions(statusFilter),
  });

  const invalidateAll = () => {
    queryClient.invalidateQueries({ queryKey: ["actions"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    queryClient.invalidateQueries({ queryKey: ["leads"] });
  };

  const approveMut = useMutation({
    mutationFn: (actionId: string) => api.approveAction(actionId, "Approved in CRM Action Centre"),
    onSuccess: () => {
      setFeedback("Action approved. You can now execute it below.");
      invalidateAll();
    },
  });

  const rejectMut = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => api.rejectAction(id, reason),
    onSuccess: () => {
      setRejectingId(null);
      setRejectReason("");
      setFeedback("Action rejected and logged.");
      invalidateAll();
    },
  });

  const executeMut = useMutation({
    mutationFn: (actionId: string) => api.executeAction(actionId),
    onSuccess: () => {
      setFeedback("Approved action executed via adapter (draft-only / simulated; no live email sent).");
      invalidateAll();
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Action Centre</h1>
        <p className="mt-1 text-sm text-slate-500">
          Human-in-the-loop approval gate and execution history. External emails are draft-only.
        </p>
      </div>

      {feedback && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
          {feedback}
        </div>
      )}

      {(approveMut.error || rejectMut.error || executeMut.error) && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-700">
          {(approveMut.error || rejectMut.error || executeMut.error)?.message}
        </div>
      )}

      {/* Pending Approvals */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">
          Pending Approvals ({pending?.total ?? 0})
        </h2>
        {loadingPending ? (
          <div className="py-8 text-center text-sm text-slate-400">Loading pending actions...</div>
        ) : !pending || pending.actions.length === 0 ? (
          <div className="py-8 text-center text-sm text-slate-400">No actions awaiting approval.</div>
        ) : (
          <div className="mt-4 divide-y divide-slate-100">
            {pending.actions.map((act) => (
              <div key={act.id} className="flex flex-wrap items-center justify-between gap-4 py-3.5">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-900">{act.action_type}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-xs uppercase text-slate-600">
                      {act.recommended_channel}
                    </span>
                    <span className="text-xs font-medium uppercase text-slate-500">
                      {act.priority} priority
                    </span>
                  </div>
                  <p className="text-xs text-slate-600">{act.recommendation_reason}</p>
                  <div className="text-xs text-slate-400">
                    Created {new Date(act.created_at).toLocaleString()} ·{" "}
                    <Link to={`/leads/${act.lead_id}`} className="text-indigo-600 hover:underline">
                      View Lead
                    </Link>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => approveMut.mutate(act.id)}
                    disabled={approveMut.isPending}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                  >
                    <Check className="h-3.5 w-3.5" /> Approve
                  </button>
                  <button
                    onClick={() => setRejectingId(act.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100"
                  >
                    <X className="h-3.5 w-3.5" /> Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Action History */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Action History</h2>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as ActionStatus | "")}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
          >
            <option value="">All Statuses</option>
            <option value="APPROVED">Approved (Ready to Execute)</option>
            <option value="EXECUTED">Executed</option>
            <option value="REJECTED">Rejected</option>
            <option value="FAILED">Failed</option>
            <option value="EXECUTION_UNKNOWN">Execution Unknown</option>
          </select>
        </div>

        {loadingAll ? (
          <div className="py-8 text-center text-sm text-slate-400">Loading action history...</div>
        ) : !allActions || allActions.actions.length === 0 ? (
          <div className="py-8 text-center text-sm text-slate-400">No actions recorded yet.</div>
        ) : (
          <div className="mt-4 divide-y divide-slate-100">
            {allActions.actions.map((act) => (
              <div key={act.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-slate-900">{act.action_type}</span>
                    <ActionStatusBadge status={act.status} />
                  </div>
                  <div className="mt-0.5 text-xs text-slate-500">
                    {act.approved_by && `Approved by ${act.approved_by} · `}
                    {act.rejected_by && `Rejected by ${act.rejected_by}: "${act.rejection_reason}" · `}
                    <Link to={`/leads/${act.lead_id}`} className="text-indigo-600 hover:underline">
                      Lead {act.lead_id.slice(0, 8)}
                    </Link>
                  </div>
                </div>
                {act.status === "APPROVED" && (
                  <button
                    onClick={() => executeMut.mutate(act.id)}
                    disabled={executeMut.isPending}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    <Play className="h-3.5 w-3.5" /> Execute
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Reject Reason Modal */}
      {rejectingId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-base font-semibold text-slate-900">Reject Action</h3>
            <p className="mt-1 text-xs text-slate-500">
              A rejection reason (min 3 characters) is required for the audit log.
            </p>
            <textarea
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              rows={3}
              placeholder="Explain why this action is rejected..."
              className="mt-3 w-full rounded-lg border border-slate-200 p-2.5 text-sm"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={() => {
                  setRejectingId(null);
                  setRejectReason("");
                }}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-600"
              >
                Cancel
              </button>
              <button
                disabled={rejectReason.trim().length < 3 || rejectMut.isPending}
                onClick={() => rejectMut.mutate({ id: rejectingId, reason: rejectReason.trim() })}
                className="rounded-lg bg-rose-600 px-4 py-1.5 text-sm font-medium text-white disabled:opacity-50"
              >
                Confirm Reject
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
