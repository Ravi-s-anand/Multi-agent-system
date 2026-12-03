import { ArrowLeft, Bot, CalendarClock, FileText, GitBranch, Hash, ScrollText, Timer, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import AgentDetail from "../components/AgentDetail";
import ExecutionGraph from "../components/ExecutionGraph";
import ExecutionLog from "../components/ExecutionLog";
import { Button, Card, CardHeader, ErrorBanner, Spinner, StatusBadge } from "../components/ui";
import { usePolling } from "../hooks/usePolling";
import { elapsedSince, formatDateTime, formatDuration } from "../lib/format";

const TERMINAL = ["COMPLETED", "PARTIAL", "FAILED"];

function Stat({ icon: Icon, label, value }) {
  return (
    <div className="flex items-center gap-3 rounded-xl bg-white px-4 py-3 ring-1 ring-inset ring-slate-200">
      <Icon className="h-4 w-4 text-slate-400" />
      <div className="min-w-0">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{label}</div>
        <div className="truncate text-sm font-medium tabular-nums text-slate-800">{value}</div>
      </div>
    </div>
  );
}

function autoSelect(execution) {
  const agents = execution.agent_executions;
  const running = agents.find((a) => a.agent_status === "RUNNING");
  if (running) return running.agent_name;
  const started = agents.filter((a) => a.agent_status !== "PENDING" && a.agent_status !== "SKIPPED");
  return (started[started.length - 1] || agents[0]).agent_name;
}

export function ExecutionHeader({ execution, children }) {
  const navigate = useNavigate();
  const title = execution.final_response?.title?.replace(/^Analysis Report — /, "") || "Project analysis";
  return (
    <div className="space-y-4">
      <button onClick={() => navigate(-1)} className="flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800 print:hidden">
        <ArrowLeft className="h-4 w-4" /> Back
      </button>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 max-w-3xl">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
            <StatusBadge status={execution.execution_status} size="lg" />
          </div>
          <p className="mt-2 text-sm leading-relaxed text-slate-500">{execution.user_input}</p>
        </div>
        <div className="flex shrink-0 gap-2">{children}</div>
      </div>
    </div>
  );
}

export default function ExecutionView() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [selected, setSelected] = useState(null);
  const [finishedId, setFinishedId] = useState(null); // stop polling once this execution is terminal
  const { data: execution, error, loading } = usePolling(
    async () => {
      const e = await api.execution(id);
      if (TERMINAL.includes(e.execution_status)) setFinishedId(id);
      return e;
    },
    1000,
    [id],
    { enabled: finishedId !== id },
  );

  if (loading && !execution) {
    return (
      <div className="flex justify-center py-24">
        <Spinner className="h-6 w-6" />
      </div>
    );
  }
  if (!execution) return <ErrorBanner error={error || { message: "Execution not found" }} />;

  const running = !TERMINAL.includes(execution.execution_status);
  const elapsed = execution.duration_seconds ?? elapsedSince(execution.created_at);
  const completed = execution.agent_executions.filter((a) => a.agent_status === "COMPLETED").length;
  const current = selected || autoSelect(execution);

  return (
    <div className="space-y-6">
      <ExecutionHeader execution={execution}>
        {execution.final_response && (
          <Button onClick={() => navigate(`/executions/${id}/report`)}>
            <FileText className="h-4 w-4" /> View report
          </Button>
        )}
      </ExecutionHeader>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon={Timer} label={running ? "Elapsed" : "Duration"} value={formatDuration(elapsed)} />
        <Stat icon={Bot} label="Agents completed" value={`${completed} / ${execution.agent_executions.length}`} />
        <Stat icon={CalendarClock} label="Submitted" value={formatDateTime(execution.created_at)} />
        <Stat icon={Hash} label="Execution id / A2A context" value={execution.id} />
      </div>

      {execution.error_message && (
        <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
          {execution.error_message}
        </div>
      )}

      <Card>
        <CardHeader
          title="Agent execution flow"
          subtitle="Orchestrator → specialist agents over A2A. Dashed edges show upstream outputs passed downstream as A2A DataParts. Click an agent for details."
          icon={GitBranch}
          actions={running && <span className="flex items-center gap-2 text-sm text-blue-600"><Spinner className="h-4 w-4 text-blue-500" /> live</span>}
        />
        <div className="bg-slate-50/50">
          <ExecutionGraph execution={execution} selected={current} onSelect={setSelected} />
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <AgentDetail execution={execution} selected={current} onSelect={setSelected} />
        </Card>
        <Card className="self-start">
          <CardHeader title="Execution log" subtitle="Orchestrator events and A2A messages" icon={ScrollText} />
          <ExecutionLog logs={execution.logs || []} follow={running} />
        </Card>
      </div>
      <ErrorBanner error={error} />
    </div>
  );
}
