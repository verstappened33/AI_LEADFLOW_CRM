import { useQuery } from "@tanstack/react-query";
import { CheckSquare, Command, LayoutDashboard, ShieldAlert, Users } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { CommandPalette } from "../components/CommandPalette";
import { api } from "../services/api";

const navItems = [
  { to: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { to: "/leads", label: "Leads", icon: Users },
  { to: "/actions", label: "Action Centre", icon: CheckSquare },
];

export function AppLayout() {
  const location = useLocation();
  const [paletteOpen, setPaletteOpen] = useState(false);

  const { data: pending } = useQuery({
    queryKey: ["actions", "pending"],
    queryFn: api.listPendingActions,
    refetchInterval: 15000,
  });

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const pendingCount = pending?.total ?? 0;

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200/80 bg-white">
        <div className="flex items-center gap-3 border-b border-slate-200/80 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-slate-900 to-indigo-900 text-xs font-bold tracking-tight text-white shadow-sm">
            LF
          </div>
          <div className="min-w-0">
            <div className="truncate text-sm font-bold text-slate-900">LeadFlow CRM</div>
            <div className="flex items-center gap-1.5 text-[11px] font-medium text-emerald-600">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              AI Lead Automation
            </div>
          </div>
        </div>

        <div className="px-3 pt-3">
          <button
            onClick={() => setPaletteOpen(true)}
            className="flex w-full items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-500 transition-colors hover:border-slate-300 hover:text-slate-700"
          >
            <span className="flex items-center gap-1.5">
              <Command className="h-3.5 w-3.5" /> Quick jump...
            </span>
            <kbd className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-500 shadow-sm ring-1 ring-slate-200">
              Ctrl K
            </kbd>
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {navItems.map(({ to, label, icon: Icon }) => {
            const isActive =
              location.pathname === to ||
              (to === "/leads" && location.pathname.startsWith("/leads/"));
            return (
              <NavLink
                key={to}
                to={to}
                className={`relative flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive ? "text-white" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                {isActive && (
                  <motion.div
                    layoutId="sidebar-active-pill"
                    transition={{ type: "spring", stiffness: 450, damping: 34 }}
                    className="absolute inset-0 rounded-lg bg-slate-900"
                  />
                )}
                <span className="relative z-10 flex items-center gap-2.5">
                  <Icon className="h-4 w-4" />
                  {label}
                </span>
                {to === "/actions" && pendingCount > 0 && (
                  <span className="relative z-10 rounded-full bg-amber-500 px-2 py-0.5 text-xs font-semibold text-white">
                    {pendingCount}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-200 p-4 text-xs text-slate-500">
          <div className="flex items-center gap-1.5 font-medium text-slate-700">
            <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
            Dev Reviewer Mode
          </div>
          <p className="mt-1 leading-relaxed">
            Connected to FastAPI only. External emails are draft-only.
          </p>
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-7xl px-6 py-6">
          <Outlet />
        </div>
      </main>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}
