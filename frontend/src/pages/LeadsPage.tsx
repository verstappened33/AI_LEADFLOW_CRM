import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, X } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ClassificationBadge, SourceBadge } from "../components/Badges";
import { api } from "../services/api";
import type { LeadClassification, LeadSource } from "../types/api";

export function LeadsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [q, setQ] = useState("");
  const [classification, setClassification] = useState<LeadClassification | "">("");
  const [source, setSource] = useState<LeadSource | "">("");
  const [reviewRequired, setReviewRequired] = useState("");
  const [sortBy, setSortBy] = useState<"created_at" | "score" | "name">("created_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);

  const [showModal, setShowModal] = useState(false);
  const [newSource, setNewSource] = useState<LeadSource>("website");
  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newCompany, setNewCompany] = useState("");
  const [newMessage, setNewMessage] = useState("");
  const [intakeNotice, setIntakeNotice] = useState<string | null>(null);

  const { data, isLoading, error } = useQuery({
    queryKey: ["leads", { q, classification, source, reviewRequired, sortBy, sortDir, page }],
    queryFn: () =>
      api.listLeads({
        q,
        classification,
        source,
        review_required: reviewRequired,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: 15,
      }),
  });

  const createMutation = useMutation({
    mutationFn: async () => {
      const id = `ui_${Date.now()}`;
      if (newSource === "instagram") {
        return api.ingestInstagramLead({
          external_lead_id: id,
          full_name: newName,
          email: newEmail || undefined,
          company: newCompany || undefined,
          message: newMessage || undefined,
        });
      }
      return api.ingestWebsiteLead({
        submission_id: id,
        name: newName,
        email: newEmail || undefined,
        company: newCompany || undefined,
        message: newMessage || undefined,
      });
    },
    onSuccess: (res: unknown) => {
      queryClient.invalidateQueries({ queryKey: ["leads"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      const data = res as { status?: string; possible_matches?: { lead_id: string }[] };
      if (data?.status === "created_with_possible_matches" && data.possible_matches?.length) {
        setIntakeNotice(
          `Lead created with ${data.possible_matches.length} possible duplicate match(es) detected (not auto-merged).`
        );
      } else {
        setIntakeNotice(null);
      }
      setShowModal(false);
      setNewName("");
      setNewEmail("");
      setNewCompany("");
      setNewMessage("");
    },
  });

  const clearFilters = () => {
    setQ("");
    setClassification("");
    setSource("");
    setReviewRequired("");
    setPage(1);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Lead Management</h1>
          <p className="mt-1 text-sm text-slate-500">
            Search, filter, and inspect leads across Website and simulated Instagram intake.
          </p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          <Plus className="h-4 w-4" />
          New Lead
        </button>
      </div>

      {intakeNotice && (
        <div className="flex items-center justify-between rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-800">
          <span>{intakeNotice}</span>
          <button onClick={() => setIntakeNotice(null)} className="text-xs font-medium underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
            placeholder="Search name, email, company, or phone..."
            className="w-full rounded-lg border border-slate-200 py-2 pl-9 pr-3 text-sm focus:border-slate-400 focus:outline-none"
          />
        </div>

        <select
          value={classification}
          onChange={(e) => {
            setClassification(e.target.value as LeadClassification | "");
            setPage(1);
          }}
          className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
        >
          <option value="">All Classifications</option>
          <option value="HOT">HOT</option>
          <option value="WARM">WARM</option>
          <option value="COLD">COLD</option>
        </select>

        <select
          value={source}
          onChange={(e) => {
            setSource(e.target.value as LeadSource | "");
            setPage(1);
          }}
          className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
        >
          <option value="">All Sources</option>
          <option value="website">Website</option>
          <option value="instagram">Instagram</option>
        </select>

        <select
          value={reviewRequired}
          onChange={(e) => {
            setReviewRequired(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
        >
          <option value="">All Review States</option>
          <option value="true">Review Required</option>
          <option value="false">No Review Needed</option>
        </select>

        <select
          value={`${sortBy}:${sortDir}`}
          onChange={(e) => {
            const [sb, sd] = e.target.value.split(":");
            setSortBy(sb as "created_at" | "score" | "name");
            setSortDir(sd as "asc" | "desc");
          }}
          className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
        >
          <option value="created_at:desc">Newest First</option>
          <option value="score:desc">Highest Score</option>
          <option value="score:asc">Lowest Score</option>
          <option value="name:asc">Name A–Z</option>
        </select>

        <button
          onClick={clearFilters}
          className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50"
        >
          Clear
        </button>
      </div>

      {/* Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        {isLoading ? (
          <div className="py-12 text-center text-sm text-slate-500">Loading leads...</div>
        ) : error ? (
          <div className="p-6 text-sm text-rose-600">
            Error loading leads: {error instanceof Error ? error.message : "Unknown error"}
          </div>
        ) : !data || data.items.length === 0 ? (
          <div className="py-12 text-center text-sm text-slate-400">
            No leads match your current filters.
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Lead</th>
                    <th className="px-4 py-3">Company</th>
                    <th className="px-4 py-3">Source</th>
                    <th className="px-4 py-3">Class</th>
                    <th className="px-4 py-3">Score</th>
                    <th className="px-4 py-3">Confidence</th>
                    <th className="px-4 py-3">Review</th>
                    <th className="px-4 py-3">Received</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.items.map((lead) => (
                    <tr
                      key={lead.lead_id}
                      onClick={() => navigate(`/leads/${lead.lead_id}`)}
                      className="group cursor-pointer transition-colors hover:bg-slate-50"
                    >
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-slate-900">{lead.name}</span>
                          <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-medium text-indigo-600 opacity-0 transition-opacity group-hover:opacity-100">
                            Inspect →
                          </span>
                        </div>
                        <div className="text-xs text-slate-500">{lead.email || lead.phone || "—"}</div>
                      </td>
                      <td className="px-4 py-3 text-slate-700">{lead.company || "—"}</td>
                      <td className="px-4 py-3">
                        <SourceBadge value={lead.source} />
                      </td>
                      <td className="px-4 py-3">
                        <ClassificationBadge value={lead.classification} />
                      </td>
                      <td className="px-4 py-3 font-semibold text-slate-900">
                        {lead.score !== null ? `${lead.score}/100` : "—"}
                      </td>
                      <td className="px-4 py-3 text-slate-600">
                        {lead.qualification_confidence !== null
                          ? `${Math.round(lead.qualification_confidence * 100)}%`
                          : "—"}
                      </td>
                      <td className="px-4 py-3">
                        {lead.review_required ? (
                          <span className="rounded-full bg-orange-50 px-2 py-0.5 text-xs font-medium text-orange-700 ring-1 ring-orange-200">
                            Required
                          </span>
                        ) : (
                          <span className="text-xs text-slate-400">Clear</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">
                        {new Date(lead.created_at).toLocaleDateString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-500">
              <span>
                Showing page {data.page} of {data.total_pages} ({data.total} total leads)
              </span>
              <div className="flex gap-2">
                <button
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                  className="rounded border border-slate-200 px-3 py-1 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  disabled={page >= data.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded border border-slate-200 px-3 py-1 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </div>

      {/* New Lead Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">Ingest New Lead</h2>
              <button onClick={() => setShowModal(false)} className="text-slate-400 hover:text-slate-600">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="mt-4 space-y-3">
              <select
                value={newSource}
                onChange={(e) => setNewSource(e.target.value as LeadSource)}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                <option value="website">Website Form</option>
                <option value="instagram">Simulated Instagram Webhook</option>
              </select>
              <input
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Full Name *"
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
              <input
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
                placeholder="Email *"
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
              <input
                value={newCompany}
                onChange={(e) => setNewCompany(e.target.value)}
                placeholder="Company"
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
              <textarea
                value={newMessage}
                onChange={(e) => setNewMessage(e.target.value)}
                rows={3}
                placeholder="Lead inquiry message..."
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
              {createMutation.error && (
                <div className="text-xs text-rose-600">
                  {createMutation.error instanceof Error ? createMutation.error.message : "Failed"}
                </div>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button
                  onClick={() => setShowModal(false)}
                  className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-600"
                >
                  Cancel
                </button>
                <button
                  disabled={!newName || !newEmail || createMutation.isPending}
                  onClick={() => createMutation.mutate()}
                  className="rounded-lg bg-slate-900 px-4 py-1.5 text-sm font-medium text-white disabled:opacity-50"
                >
                  {createMutation.isPending ? "Saving..." : "Submit Lead"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
