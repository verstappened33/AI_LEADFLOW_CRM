import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Clock, Flame, Snowflake, Sun, Users } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../services/api";

const SOURCE_COLORS = ["#0f172a", "#6366f1"];

export function DashboardPage() {
  const {
    data: summary,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: api.getDashboardSummary,
  });

  const { data: activity } = useQuery({
    queryKey: ["dashboard", "activity"],
    queryFn: () => api.getDashboardActivity(12),
  });

  if (isLoading) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="h-8 w-56 rounded-lg bg-slate-200" />
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div key={idx} className="h-24 rounded-xl border border-slate-200 bg-white p-4" />
          ))}
        </div>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="h-72 rounded-xl border border-slate-200 bg-white" />
          <div className="h-72 rounded-xl border border-slate-200 bg-white" />
        </div>
      </div>
    );
  }

  if (error || !summary) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        Failed to load dashboard data: {error instanceof Error ? error.message : "Unknown error"}
      </div>
    );
  }

  const kpis = [
    { label: "Total Leads", value: summary.kpis.total_leads, icon: Users, tone: "text-slate-900" },
    { label: "HOT Leads", value: summary.kpis.hot_leads, icon: Flame, tone: "text-rose-600" },
    { label: "WARM Leads", value: summary.kpis.warm_leads, icon: Sun, tone: "text-amber-600" },
    { label: "COLD Leads", value: summary.kpis.cold_leads, icon: Snowflake, tone: "text-sky-600" },
    { label: "Pending Approvals", value: summary.kpis.pending_approvals, icon: Clock, tone: "text-indigo-600" },
    { label: "Human Review", value: summary.kpis.review_required_leads, icon: AlertTriangle, tone: "text-orange-600" },
  ];

  const clsData = [
    { name: "HOT", count: summary.classification_distribution.HOT ?? 0, fill: "#e11d48" },
    { name: "WARM", count: summary.classification_distribution.WARM ?? 0, fill: "#d97706" },
    { name: "COLD", count: summary.classification_distribution.COLD ?? 0, fill: "#0284c7" },
    { name: "UNSCORED", count: summary.classification_distribution.UNSCORED ?? 0, fill: "#94a3b8" },
  ];

  const srcData = [
    { name: "Website", value: summary.source_distribution.website ?? 0 },
    { name: "Instagram", value: summary.source_distribution.instagram ?? 0 },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Overview Dashboard</h1>
        <p className="mt-1 text-sm text-slate-500">
          Live lead intake, AI qualification, deterministic scoring, and human-approval pipeline.
        </p>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
        {kpis.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>{label}</span>
              <Icon className={`h-4 w-4 ${tone}`} />
            </div>
            <div className={`tabular-nums mt-2 text-2xl font-bold ${tone}`}>{value}</div>
          </div>
        ))}
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Lead Classification Distribution</h2>
          <div className="mt-4 h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={clsData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {clsData.map((entry) => (
                    <Cell key={entry.name} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Leads by Source</h2>
          <div className="mt-4 h-60">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={srcData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={80} label>
                  {srcData.map((entry, idx) => (
                    <Cell key={entry.name} fill={SOURCE_COLORS[idx % SOURCE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Lead Intake Trend</h2>
          <div className="mt-4 h-60">
            {summary.intake_trend.length === 0 ? (
              <div className="flex h-full items-center justify-center text-sm text-slate-400">
                No intake data yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={summary.intake_trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="count" stroke="#0f172a" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Qualification & Action Funnel</h2>
          <div className="mt-4 h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={summary.funnel} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12 }} />
                <YAxis dataKey="stage" type="category" width={130} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#4f46e5" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent Activity */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Recent Activity</h2>
          <Link to="/leads" className="text-xs font-medium text-indigo-600 hover:text-indigo-800">
            View all leads →
          </Link>
        </div>
        <div className="mt-4 divide-y divide-slate-100">
          {!activity || activity.items.length === 0 ? (
            <div className="py-6 text-center text-sm text-slate-400">No recent activity recorded yet.</div>
          ) : (
            activity.items.map((item) => (
              <div key={item.id} className="flex items-center justify-between py-2.5 text-sm">
                <div>
                  <span className="font-medium text-slate-900">
                    {item.lead_name || item.lead_id.slice(0, 8)}
                  </span>{" "}
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-700">
                    {item.event_type}
                  </span>
                </div>
                <div className="flex items-center gap-4">
                  <span className="text-xs text-slate-400">
                    {new Date(item.created_at).toLocaleString()}
                  </span>
                  <Link
                    to={`/leads/${item.lead_id}`}
                    className="text-xs font-medium text-indigo-600 hover:underline"
                  >
                    Open
                  </Link>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
