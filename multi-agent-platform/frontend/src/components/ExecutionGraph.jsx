import { Background, Handle, MarkerType, Position, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { FileCheck2, FileText } from "lucide-react";
import { useMemo } from "react";
import { ACCENT, AGENT_BY_KEY, ORCHESTRATOR } from "../lib/agents";
import { formatDuration } from "../lib/format";
import { StatusBadge } from "./ui";

const TERMINAL = ["COMPLETED", "PARTIAL", "FAILED"];
const COLORS = { PENDING: "#cbd5e1", RUNNING: "#3b82f6", COMPLETED: "#10b981", PARTIAL: "#f59e0b", FAILED: "#f43f5e", SKIPPED: "#d4d4d8" };

// ----------------------------------------------------------------------------- nodes

function hidden(id, type, position) {
  return <Handle id={id} type={type} position={position} className="!h-2 !w-2 !min-h-0 !min-w-0 !border-0 !bg-slate-300" />;
}

function nodeRing(status, selected) {
  if (status === "RUNNING") return "ring-2 ring-blue-400 ring-pulse";
  if (selected) return "ring-2 ring-indigo-400";
  if (status === "FAILED") return "ring-1 ring-rose-300";
  if (status === "COMPLETED") return "ring-1 ring-emerald-200";
  return "ring-1 ring-slate-200";
}

function AgentNode({ data }) {
  const meta = AGENT_BY_KEY[data.key];
  const accent = ACCENT[meta?.color || "indigo"];
  const Icon = meta?.icon;
  const dim = data.status === "PENDING" || data.status === "SKIPPED";
  return (
    <div className={`w-[230px] cursor-pointer rounded-2xl bg-white p-3.5 shadow-sm transition-all hover:shadow-md ${nodeRing(data.status, data.selected)} ${dim ? "opacity-70" : ""}`}>
      {hidden("top", "target", Position.Top)}
      {hidden("left", "target", Position.Left)}
      {hidden("right", "source", Position.Right)}
      <div className="flex items-start justify-between gap-2">
        <div className={`rounded-xl p-2 ${dim ? "bg-slate-100 text-slate-400" : `${accent.bg} ${accent.text}`}`}>{Icon && <Icon className="h-5 w-5" />}</div>
        <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-500">STEP {data.sequence}</span>
      </div>
      <div className="mt-2 text-[13px] font-semibold leading-tight text-slate-900">{data.name}</div>
      <div className="mt-2 flex items-center justify-between">
        <StatusBadge status={data.status} />
        <span className="text-[11px] tabular-nums text-slate-400">{data.duration != null ? formatDuration(data.duration) : ""}</span>
      </div>
      <div className="mt-2 truncate font-mono text-[10px] text-slate-400" title={data.taskId || ""}>
        {data.taskId ? `task ${data.taskId.slice(0, 8)} · ${data.attempts} attempt${data.attempts === 1 ? "" : "s"}` : data.status === "FAILED" ? `${data.attempts} attempt${data.attempts === 1 ? "" : "s"}` : "A2A task —"}
      </div>
    </div>
  );
}

function OrchestratorNode({ data }) {
  const Icon = ORCHESTRATOR.icon;
  return (
    <div className={`w-[250px] rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-600 p-4 text-white shadow-lg ${data.status === "RUNNING" ? "ring-pulse" : ""}`}>
      {hidden("left", "target", Position.Left)}
      {hidden("right", "source", Position.Right)}
      {hidden("bottom", "source", Position.Bottom)}
      <div className="flex items-center gap-3">
        <div className="rounded-xl bg-white/15 p-2">
          <Icon className="h-5 w-5" />
        </div>
        <div>
          <div className="text-sm font-semibold">Master Orchestrator</div>
          <div className="text-[11px] text-indigo-100">LangGraph · A2A client</div>
        </div>
      </div>
      <div className="mt-3 flex items-center justify-between text-[11px] text-indigo-100">
        <span>{data.label}</span>
        <span className="tabular-nums">{data.duration != null ? formatDuration(data.duration) : ""}</span>
      </div>
    </div>
  );
}

function EndpointNode({ data }) {
  const Icon = data.kind === "report" ? FileCheck2 : FileText;
  const active = data.status === "COMPLETED" || data.status === "PARTIAL";
  return (
    <div className={`w-[190px] rounded-2xl border border-dashed bg-white p-3 ${active ? "border-emerald-300" : "border-slate-300"}`}>
      {data.kind === "report" ? hidden("left", "target", Position.Left) : hidden("right", "source", Position.Right)}
      <div className="flex items-center gap-2">
        <div className={`rounded-lg p-1.5 ${active ? "bg-emerald-50 text-emerald-600" : "bg-slate-100 text-slate-500"}`}>
          <Icon className="h-4 w-4" />
        </div>
        <div className="text-[13px] font-semibold text-slate-800">{data.title}</div>
      </div>
      <div className="mt-1.5 text-[11px] leading-snug text-slate-500">{data.subtitle}</div>
    </div>
  );
}

const nodeTypes = { agent: AgentNode, orchestrator: OrchestratorNode, endpoint: EndpointNode };

// ----------------------------------------------------------------------------- edges

function edge(id, source, target, status, { sourceHandle, targetHandle, label, dashed, curve } = {}) {
  const color = COLORS[status] || COLORS.PENDING;
  return {
    id,
    source,
    target,
    sourceHandle,
    targetHandle,
    label,
    type: curve ? "default" : "smoothstep",
    className: status === "RUNNING" ? "edge-flow" : "",
    style: { stroke: color, strokeWidth: status === "PENDING" || status === "SKIPPED" ? 1.5 : 2.25, strokeDasharray: dashed && status !== "RUNNING" ? "5 5" : undefined },
    markerEnd: { type: MarkerType.ArrowClosed, color, width: 16, height: 16 },
    labelStyle: { fontSize: 10, fontWeight: 600, fill: status === "PENDING" ? "#94a3b8" : "#475569" },
    labelBgStyle: { fill: "#ffffff" },
    labelBgPadding: [4, 2],
    labelBgBorderRadius: 4,
  };
}

function handoffStatus(src, dst) {
  if (src.agent_status !== "COMPLETED") return src.agent_status === "FAILED" ? "FAILED" : "PENDING";
  if (dst.agent_status === "RUNNING") return "RUNNING";
  return dst.agent_status === "PENDING" || dst.agent_status === "SKIPPED" ? "PENDING" : "COMPLETED";
}

// ----------------------------------------------------------------------------- graph

const AGENT_Y = 190;
const AGENT_X = (i) => i * 270;

export default function ExecutionGraph({ execution, selected, onSelect }) {
  const { nodes, edges } = useMemo(() => {
    const agents = execution.agent_executions;
    const status = execution.execution_status;
    const done = TERMINAL.includes(status);
    const runningAgent = agents.find((a) => a.agent_status === "RUNNING");

    const nodes = [
      {
        id: "request",
        type: "endpoint",
        position: { x: 0, y: 8 },
        data: { kind: "request", title: "Business request", subtitle: "Frontend → Backend API → Orchestrator", status: "COMPLETED" },
      },
      {
        id: "orchestrator",
        type: "orchestrator",
        position: { x: 392, y: 0 },
        data: {
          status: done ? status : "RUNNING",
          label: done ? `Aggregated · ${status.toLowerCase()}` : runningAgent ? `Calling ${AGENT_BY_KEY[runningAgent.agent_name]?.short ?? "agent"} via A2A` : "Discovering agents",
          duration: execution.duration_seconds,
        },
      },
      {
        id: "report",
        type: "endpoint",
        position: { x: 822, y: 8 },
        data: {
          kind: "report",
          title: "Consolidated report",
          subtitle: done && execution.final_response ? "6 sections · stored in PostgreSQL" : "Waiting for agent responses",
          status: done && execution.final_response ? status : "PENDING",
        },
      },
      ...agents.map((a, i) => ({
        id: a.agent_name,
        type: "agent",
        position: { x: AGENT_X(i), y: AGENT_Y },
        data: {
          key: a.agent_name,
          name: AGENT_BY_KEY[a.agent_name]?.name || a.display_name,
          sequence: a.sequence,
          status: a.agent_status,
          duration: a.duration_seconds,
          attempts: a.attempts,
          taskId: a.a2a_task_id,
          selected: selected === a.agent_name,
        },
      })),
    ];

    const edges = [
      edge("e-request", "request", "orchestrator", "COMPLETED", { sourceHandle: "right", targetHandle: "left", label: "REST" }),
      ...agents.map((a, i) =>
        edge(`e-a2a-${a.agent_name}`, "orchestrator", a.agent_name, a.agent_status, {
          sourceHandle: "bottom",
          targetHandle: "top",
          label: `A2A #${i + 1}`,
          curve: true,
        }),
      ),
      ...agents.slice(1).map((a, i) =>
        edge(`e-handoff-${a.agent_name}`, agents[i].agent_name, a.agent_name, handoffStatus(agents[i], a), {
          sourceHandle: "right",
          targetHandle: "left",
          label: "context",
          dashed: true,
        }),
      ),
      edge("e-report", "orchestrator", "report", done && execution.final_response ? (status === "FAILED" ? "FAILED" : "COMPLETED") : "PENDING", {
        sourceHandle: "right",
        targetHandle: "left",
        label: "aggregate",
      }),
    ];
    return { nodes, edges };
  }, [execution, selected]);

  return (
    <div className="h-[400px] w-full">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.12 }}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        zoomOnScroll={false}
        zoomOnPinch={false}
        zoomOnDoubleClick={false}
        panOnDrag={false}
        preventScrolling={false}
        onNodeClick={(_, node) => node.type === "agent" && onSelect(node.id)}
      >
        <Background gap={20} size={1} color="#e2e8f0" />
      </ReactFlow>
    </div>
  );
}
