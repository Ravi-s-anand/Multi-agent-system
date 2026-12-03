import { ArrowDownToLine, Braces, FileText, Hourglass, Loader2, MinusCircle, XCircle } from "lucide-react";
import { useState } from "react";
import { ACCENT, AGENT_BY_KEY } from "../lib/agents";
import { formatDuration, formatTime } from "../lib/format";
import Markdown from "./Markdown";
import { StatusBadge } from "./ui";

function Meta({ label, value, mono }) {
  return (
    <div className="min-w-0">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{label}</div>
      <div className={`truncate text-[13px] text-slate-700 ${mono ? "font-mono text-xs leading-5" : ""}`} title={typeof value === "string" ? value : undefined}>
        {value || "—"}
      </div>
    </div>
  );
}

export default function AgentDetail({ execution, selected, onSelect }) {
  const [view, setView] = useState("rendered");
  const agents = execution.agent_executions;
  const agent = agents.find((a) => a.agent_name === selected) || agents[0];
  const meta = AGENT_BY_KEY[agent.agent_name];
  const accent = ACCENT[meta?.color || "indigo"];
  const Icon = meta?.icon;
  const input = agent.input_payload || {};
  const a2a = input.a2a || {};

  return (
    <div>
      {/* agent tabs */}
      <div className="flex gap-1 overflow-x-auto border-b border-slate-100 px-3 pt-3">
        {agents.map((a) => {
          const m = AGENT_BY_KEY[a.agent_name];
          const active = a.agent_name === agent.agent_name;
          return (
            <button
              key={a.agent_name}
              onClick={() => onSelect(a.agent_name)}
              className={`flex items-center gap-2 whitespace-nowrap rounded-t-lg border-b-2 px-3 py-2 text-sm font-medium transition-colors ${
                active ? "border-indigo-600 text-slate-900" : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              {m?.icon && <m.icon className="h-4 w-4" />}
              {m?.short || a.display_name}
              <StatusDotMini status={a.agent_status} />
            </button>
          );
        })}
      </div>

      <div className="space-y-5 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className={`rounded-xl p-2.5 ${accent.bg} ${accent.text}`}>{Icon && <Icon className="h-5 w-5" />}</div>
            <div>
              <div className="font-semibold text-slate-900">{meta?.name || agent.display_name}</div>
              <div className="text-[13px] text-slate-500">{meta?.role}</div>
            </div>
          </div>
          <StatusBadge status={agent.agent_status} size="lg" />
        </div>

        <div className="grid grid-cols-2 gap-4 rounded-xl bg-slate-50 p-4 ring-1 ring-inset ring-slate-200 md:grid-cols-4">
          <Meta label="A2A task id" value={agent.a2a_task_id} mono />
          <Meta label="A2A endpoint" value={a2a.endpoint} mono />
          <Meta label="Skill" value={a2a.skill} mono />
          <Meta label="Context id" value={a2a.context_id ? `${a2a.context_id.slice(0, 12)}…` : null} mono />
          <Meta label="Started" value={formatTime(agent.started_at)} />
          <Meta label="Completed" value={formatTime(agent.completed_at)} />
          <Meta label="Duration" value={agent.duration_seconds != null ? formatDuration(agent.duration_seconds) : null} />
          <Meta label="Attempts" value={agent.attempts ? String(agent.attempts) : null} />
        </div>

        {agent.agent_status !== "PENDING" && agent.agent_status !== "SKIPPED" && (
          <div>
            <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <ArrowDownToLine className="h-3.5 w-3.5" /> Input received over A2A
            </div>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="rounded-lg bg-white px-2.5 py-1 text-slate-700 ring-1 ring-inset ring-slate-200">TextPart · business requirement</span>
              {(input.context_from || []).map((k) => (
                <span key={k} className="rounded-lg bg-indigo-50 px-2.5 py-1 text-indigo-700 ring-1 ring-inset ring-indigo-200">
                  DataPart · {AGENT_BY_KEY[k]?.short || k} output
                </span>
              ))}
              {(input.missing_context || []).map((k) => (
                <span key={k} className="rounded-lg bg-amber-50 px-2.5 py-1 text-amber-700 ring-1 ring-inset ring-amber-200">
                  missing · {AGENT_BY_KEY[k]?.short || k}
                </span>
              ))}
            </div>
          </div>
        )}

        {agent.error_message && (
          <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {agent.agent_status === "SKIPPED" ? <MinusCircle className="mt-0.5 h-4 w-4 shrink-0" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0" />}
            <span className="break-words">{agent.error_message}</span>
          </div>
        )}

        <div>
          <div className="mb-2 flex items-center justify-between">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Agent output (A2A artifact)</div>
            {agent.output_payload && (
              <div className="flex rounded-lg bg-slate-100 p-0.5 text-xs font-medium">
                {[
                  ["rendered", "Rendered", FileText],
                  ["json", "Structured JSON", Braces],
                ].map(([key, label, I]) => (
                  <button
                    key={key}
                    onClick={() => setView(key)}
                    className={`flex items-center gap-1 rounded-md px-2.5 py-1 ${view === key ? "bg-white text-slate-900 shadow-sm" : "text-slate-500"}`}
                  >
                    <I className="h-3.5 w-3.5" /> {label}
                  </button>
                ))}
              </div>
            )}
          </div>
          {agent.agent_status === "RUNNING" && (
            <div className="flex items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-4 py-6 text-sm text-blue-700">
              <Loader2 className="h-4 w-4 animate-spin" /> Waiting for the agent's A2A response…
            </div>
          )}
          {agent.agent_status === "PENDING" && (
            <div className="flex items-center gap-2 rounded-xl border border-dashed border-slate-300 px-4 py-6 text-sm text-slate-500">
              <Hourglass className="h-4 w-4" /> Queued — this agent runs after its upstream agents complete.
            </div>
          )}
          {!agent.output_payload && (agent.agent_status === "FAILED" || agent.agent_status === "SKIPPED") && (
            <div className="rounded-xl border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500">
              No artifact was returned. Downstream agents continued with the context that was available, and the report marks this section as unavailable.
            </div>
          )}
          {agent.output_payload &&
            (view === "rendered" ? (
              <div className="thin-scroll max-h-[640px] overflow-auto rounded-xl border border-slate-200 p-5">
                <Markdown>{agent.markdown}</Markdown>
              </div>
            ) : (
              <pre className="thin-scroll max-h-[640px] overflow-auto rounded-xl bg-slate-900 p-4 font-mono text-xs leading-relaxed text-slate-100">
                {JSON.stringify(agent.output_payload.output, null, 2)}
              </pre>
            ))}
        </div>
      </div>
    </div>
  );
}

function StatusDotMini({ status }) {
  const c = { COMPLETED: "bg-emerald-500", RUNNING: "bg-blue-500 animate-pulse", FAILED: "bg-rose-500", SKIPPED: "bg-zinc-300" }[status] || "bg-slate-300";
  return <span className={`h-1.5 w-1.5 rounded-full ${c}`} />;
}
