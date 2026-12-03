import { Activity, Database, History, LayoutDashboard, PlusCircle, Workflow } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { api } from "../api/client";
import { usePolling } from "../hooks/usePolling";
import { StatusDot } from "./ui";

export const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/new", label: "New Analysis", icon: PlusCircle },
  { to: "/executions", label: "History", icon: History },
];

function HealthRow({ icon: Icon, label, up }) {
  return (
    <div className="flex items-center justify-between text-[13px]">
      <span className="flex items-center gap-2 text-slate-400">
        <Icon className="h-3.5 w-3.5" />
        {label}
      </span>
      <span className="flex items-center gap-1.5 text-slate-300">
        <StatusDot status={up === null ? "UNKNOWN" : up ? "UP" : "FAILED"} />
        {up === null ? "…" : up ? "up" : "down"}
      </span>
    </div>
  );
}

export default function Layout({ navItems = NAV_ITEMS }) {
  const { data: health, error } = usePolling(api.health, 10000);
  const backendUp = error ? false : health ? true : null;

  return (
    <div className="flex h-full">
      <aside className="flex w-64 shrink-0 flex-col bg-slate-950 text-slate-300 print:hidden">
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="rounded-xl bg-indigo-600 p-2 shadow-lg shadow-indigo-900/40">
            <Workflow className="h-5 w-5 text-white" />
          </div>
          <div className="leading-tight">
            <div className="text-[15px] font-semibold text-white">Multi-Agent</div>
            <div className="text-xs text-slate-400">Orchestration Platform</div>
          </div>
        </div>

        <nav className="mt-2 flex-1 space-y-1 px-3">
          {navItems.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive ? "bg-indigo-600/20 text-white ring-1 ring-inset ring-indigo-500/40" : "text-slate-400 hover:bg-white/5 hover:text-white"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="m-3 space-y-2.5 rounded-xl bg-white/5 p-4 ring-1 ring-inset ring-white/10">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">System health</div>
          <HealthRow icon={Activity} label="Backend API" up={backendUp} />
          <HealthRow icon={Database} label="PostgreSQL" up={backendUp === false ? false : health ? health.database === "up" : null} />
          <HealthRow icon={Workflow} label="Orchestrator" up={backendUp === false ? false : health ? health.orchestrator === "up" : null} />
          <div className="pt-1 text-[11px] text-slate-500">A2A protocol 1.0 · LangGraph · Podman</div>
        </div>
      </aside>

      <main className="thin-scroll flex-1 overflow-y-auto print:overflow-visible">
        <div className="mx-auto max-w-7xl px-8 py-8 print:max-w-none print:p-0">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
