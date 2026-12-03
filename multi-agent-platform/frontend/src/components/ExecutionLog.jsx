import { useEffect, useRef } from "react";
import { AGENT_BY_KEY } from "../lib/agents";
import { formatTime } from "../lib/format";

const LEVEL = {
  INFO: "bg-slate-100 text-slate-600",
  A2A: "bg-violet-100 text-violet-700",
  WARNING: "bg-amber-100 text-amber-700",
  ERROR: "bg-rose-100 text-rose-700",
};

export default function ExecutionLog({ logs, follow }) {
  const ref = useRef(null);
  useEffect(() => {
    if (follow && ref.current) ref.current.scrollTop = ref.current.scrollHeight;
  }, [logs.length, follow]);

  if (!logs.length) return <div className="px-5 py-8 text-center text-sm text-slate-400">No log entries yet.</div>;
  return (
    <div ref={ref} className="thin-scroll max-h-[640px] overflow-y-auto px-2 py-2">
      {logs.map((l, i) => (
        <div key={i} className="rounded-md border-b border-slate-50 px-3 py-2 last:border-0 hover:bg-slate-50">
          <div className="flex items-center gap-2 font-mono text-[11px]">
            <span className="tabular-nums text-slate-400">{formatTime(l.ts)}</span>
            <span className={`rounded px-1.5 text-[10px] font-semibold leading-4 ${LEVEL[l.level] || LEVEL.INFO}`}>{l.level}</span>
            {l.agent && <span className="truncate text-indigo-600">{AGENT_BY_KEY[l.agent]?.short || l.agent}</span>}
          </div>
          <div className="mt-0.5 break-words text-[13px] leading-snug text-slate-700">{l.message}</div>
        </div>
      ))}
    </div>
  );
}
