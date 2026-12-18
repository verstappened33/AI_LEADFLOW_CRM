import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Calculator, Sparkles, Workflow } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { ActionStatusBadge, ClassificationBadge, SourceBadge } from "../components/Badges";
import { ScoreTiltCard } from "../components/ScoreTiltCard";
import { api } from "../services/api";

export function LeadDetailPage() {
  const { leadId = "" } = useParams();
  const queryClient = useQueryClient();

  const { data, isLoading, error } = useQuery({
    queryKey: ["lead", leadId],
    queryFn: () => api.getLeadDetail(leadId),
    enabled: Boolean(leadId),
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["lead", leadId] });
    queryClient.invalidateQueries({ queryKey: ["leads"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    queryClient.invalidateQueries({ queryKey: ["actions"] });
  };

  const qualifyMut = useMutation({ mutationFn: () => api.qualifyLead(leadId), onSuccess: refresh });
  const scoreMut = useMutation({ mutationFn: () => api.scoreLead(leadId), onSuccess: refresh });
  const recommendMut = useMutation({ mutationFn: () => api.recommendAction(leadId), onSuccess: refresh });

  if (isLoading) {
    return <div className="py-16 text-center text-sm text-slate-500">Loading lead details...</div>;
  }

  if (error || !data) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        {error instanceof Error ? error.message : "Lead not found."}
      </div>
    );
  }

  const latestQual = data.qualifications[data.qualifications.length - 1] ?? null;
  const latestScore = data.scores[data.scores.length - 1] ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link to="/leads" className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-900">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Leads
          </Link>
          <div className="mt-1 flex items-center gap-3">
            <h1 className="text-2xl font-semibold text-slate-900">{data.lead.name}</h1>
            <SourceBadge value={data.lead.source} />
            <ClassificationBadge value={latestScore?.classification ?? null} />
          </div>
          <p className="mt-0.5 text-sm text-slate-500">
            {[data.lead.company, data.lead.email, data.lead.phone].filter(Boolean).join(" · ")}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => qualifyMut.mutate()}
            disabled={qualifyMut.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5 text-indigo-600" />
            {qualifyMut.isPending ? "Qualifying..." : "Qualify (Gemini)"}
          </button>
          <button
            onClick={() => scoreMut.mutate()}
            disabled={scoreMut.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
          >
            <Calculator className="h-3.5 w-3.5 text-emerald-600" />
            {scoreMut.isPending ? "Scoring..." : "Score Lead"}
          </button>
          <button
            onClick={() => recommendMut.mutate()}
            disabled={recommendMut.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            <Workflow className="h-3.5 w-3.5" />
            {recommendMut.isPending ? "Routing..." : "Recommend Action"}
          </button>
        </div>
      </div>

      {(qualifyMut.error || scoreMut.error || recommendMut.error) && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
          {(qualifyMut.error || scoreMut.error || recommendMut.error)?.message}
        </div>
      )}

      {/* 1. Original Lead Message */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">1. Original Lead Information</h2>
        <p className="mt-3 rounded-lg bg-slate-50 p-4 text-sm leading-relaxed text-slate-800">
          {data.lead.message || "No message provided."}
        </p>
        <div className="mt-3 text-xs text-slate-500">
          Received: {new Date(data.lead.created_at).toLocaleString()} · Lead ID: <code>{data.lead.lead_id}</code>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* 2. AI Qualification & Evidence */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">2. AI Qualification & Evidence</h2>
          {qualifyMut.isPending ? (
            <div className="mt-4 space-y-3 animate-pulse">
              <div className="flex items-center gap-2 text-xs font-medium text-indigo-600">
                <Sparkles className="h-3.5 w-3.5 animate-spin" />
                Gemini is extracting structured qualification & verifying verbatim evidence...
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="h-5 rounded bg-slate-100" />
                <div className="h-5 rounded bg-slate-100" />
                <div className="h-5 rounded bg-slate-100" />
                <div className="h-5 rounded bg-slate-100" />
              </div>
              <div className="h-14 rounded-lg bg-slate-100" />
            </div>
          ) : !latestQual ? (
            <p className="mt-3 text-sm text-slate-400">Not qualified yet. Click &ldquo;Qualify (Gemini)&rdquo; above.</p>
          ) : (
            <div className="mt-3 space-y-4 text-sm">
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div><span className="text-slate-500">Intent:</span> <strong className="uppercase">{latestQual.intent}</strong></div>
                <div><span className="text-slate-500">Urgency:</span> <strong className="uppercase">{latestQual.urgency}</strong></div>
                <div><span className="text-slate-500">Budget:</span> <strong>{latestQual.budget !== null ? `${latestQual.budget} ${latestQual.currency || ""}` : "None"}</strong></div>
                <div><span className="text-slate-500">Budget Status:</span> <strong>{latestQual.budget_status || "—"}</strong></div>
                <div><span className="text-slate-500">Timeline:</span> <strong>{latestQual.timeline ? `${latestQual.timeline.raw_text} (${latestQual.timeline.timeframe_category})` : "None"}</strong></div>
                <div><span className="text-slate-500">Authority:</span> <strong className="uppercase">{latestQual.decision_maker_likelihood}</strong></div>
                <div><span className="text-slate-500">Industry:</span> <strong>{latestQual.industry || "—"}</strong></div>
                <div><span className="text-slate-500">Confidence:</span> <strong>{Math.round(latestQual.confidence * 100)}%</strong></div>
              </div>

              <div>
                <div className="text-xs font-semibold text-slate-700">Supporting Evidence</div>
                <div className="mt-1.5 space-y-1.5">
                  {latestQual.evidence.length === 0 ? (
                    <div className="text-xs text-slate-400">No evidence quotes recorded.</div>
                  ) : (
                    latestQual.evidence.map((ev, idx) => (
                      <div key={idx} className="rounded-md border border-slate-200 bg-slate-50 p-2 text-xs">
                        <span className="font-semibold text-slate-700">{ev.field}</span>{" "}
                        <span className="rounded bg-white px-1.5 py-0.5 text-[10px] uppercase text-slate-500 ring-1 ring-slate-200">
                          {ev.evidence_type}
                        </span>
                        <div className="mt-1 italic text-slate-700">&ldquo;{ev.quote}&rdquo;</div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* 3. Score Breakdown */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">3. Deterministic Score Breakdown</h2>
          {!latestScore ? (
            <p className="mt-3 text-sm text-slate-400">Not scored yet. Click &ldquo;Score Lead&rdquo; above.</p>
          ) : (
            <div className="mt-3 space-y-4">
              <ScoreTiltCard
                score={latestScore.score}
                classification={latestScore.classification}
                buyingReadiness={latestScore.buying_readiness_score}
                businessFit={latestScore.business_fit_score}
                scoringVersion={latestScore.scoring_version}
              />

              {latestScore.review_required && (
                <div className="rounded-lg border border-orange-200 bg-orange-50 p-3 text-xs text-orange-800">
                  <div className="font-semibold">Human Review Required</div>
                  <ul className="mt-1 list-disc pl-4">
                    {latestScore.review_reasons.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="space-y-3 text-xs">
                {Object.entries(latestScore.factor_scores).map(([factor, pts]) => {
                  const maxPts = latestScore.maximum_factor_scores[factor] ?? 20;
                  const pct = maxPts > 0 ? Math.min(100, Math.round((pts / maxPts) * 100)) : 0;
                  return (
                    <div key={factor} className="space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-medium capitalize text-slate-700">
                          {factor.replace(/_/g, " ")}
                        </span>
                        <span className="tabular-nums font-semibold text-slate-900">
                          {pts} / {maxPts}
                        </span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-indigo-600 transition-all duration-300"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* 4. Action History */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">4. Action & Transition History</h2>
        {data.actions.length === 0 ? (
          <p className="mt-3 text-sm text-slate-400">No actions recommended yet.</p>
        ) : (
          <div className="mt-3 space-y-4">
            {data.actions.map(({ action, transitions }) => (
              <div key={action.id} className="rounded-lg border border-slate-200 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-900">{action.action_type}</span>
                    <ActionStatusBadge status={action.status} />
                  </div>
                  <Link to="/actions" className="text-xs font-medium text-indigo-600 hover:underline">
                    Manage in Action Centre →
                  </Link>
                </div>
                <p className="mt-1 text-xs text-slate-600">{action.recommendation_reason}</p>
                <div className="mt-3 space-y-1 border-t border-slate-100 pt-2 text-xs text-slate-500">
                  {transitions.map((t) => (
                    <div key={t.id} className="flex justify-between">
                      <span>
                        {t.from_status || "NEW"} → <strong>{t.to_status}</strong>{" "}
                        {t.actor_id ? `by ${t.actor_id}` : ""} {t.reason ? `(${t.reason})` : ""}
                      </span>
                      <span>{new Date(t.created_at).toLocaleString()}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
