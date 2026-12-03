import { ArrowRight, BrainCircuit } from "lucide-react";
import { Fragment } from "react";
import { ACCENT, AGENT_BY_KEY } from "../lib/agents";
import { elapsedSince, formatDuration } from "../lib/format";
import { StatusBadge } from "./ui";

const TERMINAL = ["COMPLETED", "PARTIAL", "FAILED"];

/** Compact horizontal pipeline: Orchestrator -> 4 agents with live status. */
export default function LiveTracker({ execution }) {
  if (!execution) return null;
  const running = !TERMINAL.includes(execution.execution_status);
  const elapsed = execution.duration_seconds ?? elapsedSince(execution.created_at);
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <StatusBadge status={execution.execution_status} size="lg" />
          <span className="text-sm text-slate-500">
            {running ? "Elapsed" : "Finished in"} <span className="tabular-nums font-medium text-slate-700">{formatDuration(elapsed)}</span>
          </span>
        </div>
        <code className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-500">execution {execution.id.slice(0, 12)}</code>
      </div>
      <div className="flex items-stretch gap-2 overflow-x-auto pb-1">
        <Step icon={BrainCircuit} color="indigo" label="Orchestrator" status={running ? "RUNNING" : execution.execution_status === "FAILED" ? "FAILED" : "COMPLETED"} />
        {execution.agent_executions.map((a) => {
          const meta = AGENT_BY_KEY[a.agent_name];
          return (
            <Fragment key={a.agent_name}>
              <ArrowRight className={`h-4 w-4 shrink-0 self-center ${a.agent_status === "PENDING" ? "text-slate-300" : "text-indigo-400"}`} />
              <Step icon={meta?.icon} color={meta?.color || "indigo"} label={meta?.short || a.display_name} status={a.agent_status} duration={a.duration_seconds} />
            </Fragment>
          );
        })}
      </div>
    </div>
  );
}

function Step({ icon: Icon, color, label, status, duration }) {
  const accent = ACCENT[color];
  const ring = status === "RUNNING" ? "ring-2 ring-blue-400 ring-pulse" : status === "FAILED" ? "ring-1 ring-rose-300" : "ring-1 ring-slate-200";
  return (
    <div className={`flex min-w-[140px] flex-1 flex-col items-center gap-2 rounded-xl bg-white px-3 py-3 text-center transition-all ${ring}`}>
      <div className={`rounded-lg p-2 ${status === "PENDING" ? "bg-slate-100 text-slate-400" : `${accent.bg} ${accent.text}`}`}>
        {Icon && <Icon className="h-5 w-5" />}
      </div>
      <div className="text-[13px] font-medium text-slate-800">{label}</div>
      <StatusBadge status={status} />
      {duration != null && <div className="text-[11px] tabular-nums text-slate-400">{formatDuration(duration)}</div>}
    </div>
  );
}
