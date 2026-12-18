import type { ActionStatus, LeadClassification, LeadSource } from "../types/api";

export function ClassificationBadge({ value }: { value: LeadClassification | null }) {
  if (!value) {
    return (
      <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
        UNSCORED
      </span>
    );
  }
  const styles: Record<LeadClassification, string> = {
    HOT: "bg-rose-50 text-rose-700 ring-1 ring-inset ring-rose-200",
    WARM: "bg-amber-50 text-amber-700 ring-1 ring-inset ring-amber-200",
    COLD: "bg-sky-50 text-sky-700 ring-1 ring-inset ring-sky-200",
  };
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${styles[value]}`}>
      {value}
    </span>
  );
}

export function SourceBadge({ value }: { value: LeadSource }) {
  return (
    <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium capitalize text-slate-700">
      {value}
    </span>
  );
}

export function ActionStatusBadge({ status }: { status: ActionStatus | string }) {
  const styles: Record<string, string> = {
    PENDING_APPROVAL: "bg-amber-50 text-amber-700 ring-1 ring-amber-200",
    APPROVED: "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200",
    EXECUTING: "bg-blue-50 text-blue-700 ring-1 ring-blue-200",
    EXECUTED: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
    REJECTED: "bg-rose-50 text-rose-700 ring-1 ring-rose-200",
    FAILED: "bg-red-50 text-red-700 ring-1 ring-red-200",
    EXECUTION_UNKNOWN: "bg-orange-50 text-orange-800 ring-1 ring-orange-200",
    CANCELLED: "bg-slate-100 text-slate-600",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
        styles[status] || "bg-slate-100 text-slate-700"
      }`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}
