import { Activity, Bot, CheckCircle2, ChevronRight, FileSearch, History, IdCard, PlusCircle, RefreshCw, Timer, XCircle } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import AgentCardModal from "../components/AgentCardModal";
import ExecutionTable from "../components/ExecutionTable";
import { Button, Card, CardHeader, EmptyState, ErrorBanner, Spinner, StatusBadge, StatusDot } from "../components/ui";
import { usePolling } from "../hooks/usePolling";
import { ACCENT, AGENT_BY_KEY, ORCHESTRATOR } from "../lib/agents";
import { formatDuration, timeAgo } from "../lib/format";

function Kpi({ label, value, hint, icon: Icon, accent }) {
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-[13px] font-medium text-slate-500">{label}</div>
          <div className="mt-2 text-3xl font-semibold tabular-nums tracking-tight text-slate-900">{value ?? "—"}</div>
          {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
        </div>
        <div className={`rounded-xl p-2.5 ${accent}`}>
          <Icon className="h-5 w-5" />
        </div>
      </div>
    </Card>
  );
}

function AgentTile({ agent, onShowCard }) {
  const meta = AGENT_BY_KEY[agent.agent_name] || { icon: Bot, color: "indigo", short: agent.display_name };
  const accent = ACCENT[meta.color];
  const Icon = meta.icon;
  return (
    <div className="flex flex-col rounded-xl border border-slate-200 p-4 transition-shadow hover:shadow-md">
      <div className="flex items-start justify-between gap-2">
        <div className={`rounded-xl p-2.5 ${accent.bg} ${accent.text}`}>
          <Icon className="h-5 w-5" />
        </div>
        <StatusBadge status={agent.agent_status} />
      </div>
      <div className="mt-3 font-semibold text-slate-900">{agent.display_name}</div>
      <div className="mt-0.5 text-[13px] text-slate-500">{meta.role}</div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {(agent.skills || []).map((s) => (
          <span key={s.id} className="rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600" title={s.description}>
            {s.id}
          </span>
        ))}
      </div>
      <div className="mt-auto flex items-center justify-between pt-4 text-xs text-slate-500">
        <span>{agent.protocol || "A2A"}</span>
        <span title={agent.last_health_check || ""}>checked {timeAgo(agent.last_health_check)}</span>
      </div>
      {agent.last_error && agent.agent_status !== "HEALTHY" && (
        <div className="mt-2 truncate rounded-md bg-rose-50 px-2 py-1 text-xs text-rose-600" title={agent.last_error}>
          {agent.last_error}
        </div>
      )}
      <Button variant="secondary" className="mt-3 w-full" onClick={() => onShowCard(agent)} disabled={agent.agent_status !== "HEALTHY"}>
        <IdCard className="h-4 w-4" /> View Agent Card
      </Button>
    </div>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const stats = usePolling(api.stats, 5000);
  const executions = usePolling(() => api.executions({ limit: 6 }), 5000);
  const agents = usePolling(api.agents, 15000);
  const [cardAgent, setCardAgent] = useState(null);

  const s = stats.data;
  const agentList = agents.data?.agents || [];
  const healthy = agentList.filter((a) => a.agent_status === "HEALTHY").length;
  const orchestratorStatus = agents.data?.orchestrator_status;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-xs font-semibold uppercase tracking-wider text-indigo-600">AI Project Analysis & Recommendation</div>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">Multi-Agent Orchestration Platform</h1>
          <p className="mt-1 text-sm text-slate-500">
            A Master Orchestrator coordinates four specialist AI agents over Google's Agent-to-Agent (A2A) protocol.
          </p>
        </div>
        <Button onClick={() => navigate("/new")}>
          <PlusCircle className="h-4 w-4" /> New analysis
        </Button>
      </div>

      <ErrorBanner error={stats.error && !s ? stats.error : null} />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <Kpi label="Total executions" value={s?.total_executions} icon={Activity} accent="bg-indigo-50 text-indigo-600"
             hint={s?.running_executions ? `${s.running_executions} running now` : "all time"} />
        <Kpi label="Successful" value={s?.successful_executions} icon={CheckCircle2} accent="bg-emerald-50 text-emerald-600"
             hint={s?.total_executions ? `${Math.round((100 * s.successful_executions) / s.total_executions)}% success rate` : "—"} />
        <Kpi label="Failed" value={s?.failed_executions} icon={XCircle} accent="bg-rose-50 text-rose-600"
             hint={s ? `${s.partial_executions} partial (degraded)` : null} />
        <Kpi label="Active agents" value={agents.data ? `${healthy}/${agentList.length}` : s ? `${s.active_agents}/${s.total_agents}` : null}
             icon={Bot} accent="bg-sky-50 text-sky-600" hint="discovered via A2A Agent Cards" />
        <Kpi label="Avg. duration" value={s ? formatDuration(s.average_duration_seconds) : null} icon={Timer}
             accent="bg-violet-50 text-violet-600" hint="per end-to-end analysis" />
      </div>

      <Card>
        <CardHeader
          title="Agent health"
          subtitle="Each agent runs in its own container and is health-checked by reading its A2A Agent Card"
          icon={Bot}
          actions={
            <Button variant="ghost" onClick={agents.refresh} title="Re-read all Agent Cards">
              <RefreshCw className={`h-4 w-4 ${agents.loading ? "animate-spin" : ""}`} /> Refresh
            </Button>
          }
        />
        <div className="p-5">
          <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl bg-gradient-to-r from-indigo-50 to-white px-4 py-3 ring-1 ring-inset ring-indigo-100">
            <div className="rounded-lg bg-indigo-600 p-2 text-white">
              <ORCHESTRATOR.icon className="h-4 w-4" />
            </div>
            <div className="flex-1">
              <div className="font-medium text-slate-900">{ORCHESTRATOR.name}</div>
              <div className="text-xs text-slate-500">{ORCHESTRATOR.role}</div>
            </div>
            <span className="flex items-center gap-2 text-sm text-slate-600">
              <StatusDot status={orchestratorStatus || "UNKNOWN"} />
              {orchestratorStatus === "UP" ? "Online" : orchestratorStatus === "UNREACHABLE" ? "Unreachable" : "Checking…"}
            </span>
          </div>
          {agents.loading && !agents.data ? (
            <div className="flex justify-center py-10">
              <Spinner />
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
              {agentList.map((a) => (
                <AgentTile key={a.agent_name} agent={a} onShowCard={setCardAgent} />
              ))}
            </div>
          )}
          <ErrorBanner error={agents.error} className="mt-4" />
        </div>
      </Card>

      <Card>
        <CardHeader
          title="Recent executions"
          subtitle="Latest analyses and their outcome"
          icon={History}
          actions={
            <Button variant="ghost" onClick={() => navigate("/executions")}>
              View all <ChevronRight className="h-4 w-4" />
            </Button>
          }
        />
        {executions.data?.items?.length ? (
          <ExecutionTable items={executions.data.items} />
        ) : executions.loading ? (
          <div className="flex justify-center py-10">
            <Spinner />
          </div>
        ) : (
          <EmptyState
            icon={FileSearch}
            title="No executions yet"
            description="Submit a business requirement to watch the agents collaborate."
            action={
              <Button onClick={() => navigate("/new")}>
                <PlusCircle className="h-4 w-4" /> Start your first analysis
              </Button>
            }
          />
        )}
      </Card>

      <AgentCardModal agentKey={cardAgent?.agent_name} agentName={cardAgent?.display_name} onClose={() => setCardAgent(null)} />
    </div>
  );
}
