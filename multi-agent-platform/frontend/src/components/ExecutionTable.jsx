import { ChevronRight, FileText } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { formatDuration, timeAgo, truncate } from "../lib/format";
import { StatusBadge } from "./ui";

function AgentProgress({ done, total, status }) {
  const color = status === "FAILED" ? "bg-rose-500" : status === "PARTIAL" ? "bg-amber-500" : "bg-emerald-500";
  return (
    <div className="flex items-center gap-2">
      <div className="flex gap-0.5">
        {Array.from({ length: total }).map((_, i) => (
          <span key={i} className={`h-1.5 w-4 rounded-full ${i < done ? color : "bg-slate-200"}`} />
        ))}
      </div>
      <span className="text-xs tabular-nums text-slate-500">
        {done}/{total}
      </span>
    </div>
  );
}

export default function ExecutionTable({ items }) {
  const navigate = useNavigate();
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-slate-100 text-xs uppercase tracking-wider text-slate-500">
            <th className="px-5 py-2.5 font-medium">Status</th>
            <th className="px-3 py-2.5 font-medium">Request</th>
            <th className="px-3 py-2.5 font-medium">Agents</th>
            <th className="px-3 py-2.5 font-medium">Duration</th>
            <th className="px-3 py-2.5 font-medium">Submitted</th>
            <th className="px-3 py-2.5 font-medium">Report</th>
            <th className="w-8" />
          </tr>
        </thead>
        <tbody>
          {items.map((e) => (
            <tr
              key={e.id}
              onClick={() => navigate(`/executions/${e.id}`)}
              className="group cursor-pointer border-b border-slate-50 last:border-0 hover:bg-slate-50"
            >
              <td className="px-5 py-3">
                <StatusBadge status={e.execution_status} />
              </td>
              <td className="max-w-md px-3 py-3">
                <div className="font-medium text-slate-800">{e.title ? e.title.replace(/^Analysis Report — /, "") : "Analysis in progress"}</div>
                <div className="truncate text-xs text-slate-500" title={e.user_input}>
                  {truncate(e.user_input, 110)}
                </div>
              </td>
              <td className="px-3 py-3">
                <AgentProgress done={e.agents_completed} total={e.agents_total} status={e.execution_status} />
              </td>
              <td className="px-3 py-3 tabular-nums text-slate-600">{formatDuration(e.duration_seconds)}</td>
              <td className="whitespace-nowrap px-3 py-3 text-slate-500">{timeAgo(e.created_at)}</td>
              <td className="px-3 py-3">
                {e.title ? (
                  <button
                    onClick={(ev) => {
                      ev.stopPropagation();
                      navigate(`/executions/${e.id}/report`);
                    }}
                    className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-indigo-600 ring-1 ring-inset ring-indigo-200 hover:bg-indigo-50"
                    title="Open the consolidated report"
                  >
                    <FileText className="h-3.5 w-3.5" /> Report
                  </button>
                ) : (
                  <span className="text-xs text-slate-400">—</span>
                )}
              </td>
              <td className="pr-4 text-slate-300 group-hover:text-slate-500">
                <ChevronRight className="h-4 w-4" />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
