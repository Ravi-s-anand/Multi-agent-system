import { CalendarRange, Download, FileWarning, GitBranch, Layers, Loader2, Printer, ShieldAlert, Sparkles, Target } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import Markdown from "../components/Markdown";
import { Button, Card, ErrorBanner, Spinner } from "../components/ui";
import { usePolling } from "../hooks/usePolling";
import { AGENT_BY_KEY, ORCHESTRATOR } from "../lib/agents";
import { formatDateTime, formatDuration } from "../lib/format";
import { ExecutionHeader } from "./ExecutionView";

const TERMINAL = ["COMPLETED", "PARTIAL", "FAILED"];

const RISK_STYLE = {
  Low: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  Medium: "bg-amber-50 text-amber-700 ring-amber-200",
  High: "bg-orange-50 text-orange-700 ring-orange-200",
  Critical: "bg-rose-50 text-rose-700 ring-rose-200",
};

// The card header already shows the section title, so drop the agent's own leading "## ..." heading.
const stripLeadingHeading = (md) => (md || "").replace(/^\s*##\s+[^\n]*\n+/, "");

function sourceLabel(key) {
  return key === "orchestrator" ? ORCHESTRATOR.short : AGENT_BY_KEY[key]?.name || key;
}

function reportToMarkdown(execution, report) {
  const lines = [
    `# ${report.title}`,
    "",
    `- **Status:** ${report.status}`,
    `- **Execution id / A2A context:** ${execution.id}`,
    `- **Generated:** ${formatDateTime(report.generated_at)}`,
    execution.duration_seconds != null ? `- **Processing time:** ${formatDuration(execution.duration_seconds)}` : null,
    "",
    "## Business request",
    "",
    `> ${execution.user_input.replace(/\n/g, "\n> ")}`,
    "",
  ].filter((l) => l !== null);
  for (const s of report.sections) {
    lines.push(s.markdown.trim(), "", `_Source: ${sourceLabel(s.source_agent)}_`, "", "---", "");
  }
  return lines.join("\n");
}

function download(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/markdown;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function Highlight({ icon: Icon, label, value, detail, badge }) {
  return (
    <div className="rounded-xl bg-white p-4 ring-1 ring-inset ring-slate-200">
      <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
        <Icon className="h-3.5 w-3.5" /> {label}
      </div>
      <div className="mt-2 flex items-baseline gap-2">
        {badge ? (
          <span className={`rounded-full px-2.5 py-0.5 text-sm font-semibold ring-1 ring-inset ${badge}`}>{value}</span>
        ) : (
          <span className="text-2xl font-semibold tabular-nums text-slate-900">{value}</span>
        )}
      </div>
      <div className="mt-1.5 text-[13px] leading-snug text-slate-500">{detail}</div>
    </div>
  );
}

function Highlights({ h }) {
  const na = "—";
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <Highlight
        icon={Target}
        label="Requirements"
        value={h.functional_requirements || h.non_functional_requirements ? h.functional_requirements + h.non_functional_requirements : na}
        detail={`${h.functional_requirements} functional · ${h.non_functional_requirements} non-functional${h.domain ? ` · ${h.domain}` : ""}`}
      />
      <Highlight icon={Layers} label="Architecture" value={h.components || na} detail={h.architecture_style ? `components · ${h.architecture_style}` : "Architecture not available"} />
      <Highlight
        icon={ShieldAlert}
        label="Overall risk"
        value={h.overall_risk_level || "Not assessed"}
        badge={RISK_STYLE[h.overall_risk_level] || "bg-slate-100 text-slate-500 ring-slate-200"}
        detail={h.risks ? `${h.critical_high_risks} high/critical of ${h.risks} risks, all with mitigations` : "Security assessment not available"}
      />
      <Highlight
        icon={CalendarRange}
        label="Delivery estimate"
        value={h.duration_weeks ? `${h.duration_weeks} wks` : na}
        detail={h.phases ? `${h.phases} phases · ${h.milestones} milestones` : "Roadmap not available"}
      />
    </div>
  );
}

function Toc({ sections, active }) {
  return (
    <nav className="sticky top-6 space-y-1 print:hidden">
      <div className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Report sections</div>
      {sections.map((s, i) => (
        <button
          key={s.id}
          onClick={() => document.getElementById(s.id)?.scrollIntoView({ behavior: "smooth", block: "start" })}
          className={`flex w-full items-start gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] transition-colors ${
            active === s.id ? "bg-indigo-50 font-medium text-indigo-700" : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          <span className={`mt-px tabular-nums ${active === s.id ? "text-indigo-400" : "text-slate-400"}`}>{i + 1}.</span>
          <span className="flex-1">{s.title}</span>
          {!s.available && <FileWarning className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" title="Section unavailable" />}
        </button>
      ))}
    </nav>
  );
}

function Section({ section, index }) {
  const meta = AGENT_BY_KEY[section.source_agent];
  const Icon = meta?.icon || ORCHESTRATOR.icon;
  return (
    <Card id={section.id} className={`scroll-mt-6 break-inside-avoid-page ${section.available ? "" : "border-amber-200"}`}>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-6 py-4">
        <div className="flex items-center gap-3">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-slate-900 text-[13px] font-semibold text-white">{index + 1}</span>
          <h2 className="text-lg font-semibold text-slate-900">{section.title}</h2>
        </div>
        <span className="flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600">
          <Icon className="h-3.5 w-3.5" /> {sourceLabel(section.source_agent)}
        </span>
      </div>
      <div className="px-6 py-5">
        <Markdown>{stripLeadingHeading(section.markdown)}</Markdown>
      </div>
    </Card>
  );
}

function useActiveSection(ids) {
  const [active, setActive] = useState(ids[0]);
  useEffect(() => {
    if (!ids.length) return undefined;
    // Sections are long, so an IntersectionObserver misses them while they span the viewport.
    // Instead: the active section is the last one whose top has scrolled past a line near the top.
    const scroller = document.querySelector("main") || window;
    const update = () => {
      let current = ids[0];
      for (const id of ids) {
        const el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top <= 140) current = id;
      }
      const atBottom = scroller !== window && scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 4;
      setActive(atBottom ? ids[ids.length - 1] : current);
    };
    // Scroll events already fire at most once per frame; six getBoundingClientRect calls are cheap.
    update();
    scroller.addEventListener("scroll", update, { passive: true });
    return () => scroller.removeEventListener("scroll", update);
  }, [ids]);
  return active;
}

export default function ReportView() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [finishedId, setFinishedId] = useState(null);
  const { data: execution, error, loading } = usePolling(
    async () => {
      const e = await api.execution(id);
      if (TERMINAL.includes(e.execution_status)) setFinishedId(id);
      return e;
    },
    1500,
    [id],
    { enabled: finishedId !== id },
  );
  const report = execution?.final_response;
  const sectionIds = useMemo(() => (report?.sections || []).map((s) => s.id), [report]);
  const active = useActiveSection(sectionIds);

  if (loading && !execution) {
    return (
      <div className="flex justify-center py-24">
        <Spinner className="h-6 w-6" />
      </div>
    );
  }
  if (!execution) return <ErrorBanner error={error || { message: "Execution not found" }} />;

  const flowButton = (
    <Button variant="secondary" onClick={() => navigate(`/executions/${id}`)} className="print:hidden">
      <GitBranch className="h-4 w-4" /> Execution flow
    </Button>
  );

  if (!report) {
    const running = !TERMINAL.includes(execution.execution_status);
    return (
      <div className="space-y-6">
        <ExecutionHeader execution={execution}>{flowButton}</ExecutionHeader>
        <Card className="flex flex-col items-center px-6 py-16 text-center">
          {running ? <Loader2 className="h-8 w-8 animate-spin text-blue-500" /> : <FileWarning className="h-8 w-8 text-rose-500" />}
          <p className="mt-4 font-medium text-slate-800">{running ? "The report is being generated" : "No report was produced"}</p>
          <p className="mt-1 max-w-md text-sm text-slate-500">
            {running
              ? `The specialist agents are still working (${execution.agent_executions.filter((a) => a.agent_status === "COMPLETED").length} of ${execution.agent_executions.length} done). This page updates automatically.`
              : execution.error_message || "The execution failed before the orchestrator could aggregate the agent responses."}
          </p>
        </Card>
        <ErrorBanner error={error} />
      </div>
    );
  }

  const unavailable = report.sections.filter((s) => !s.available);
  const rec = report.final_recommendations || {};

  return (
    <div className="space-y-6">
      <ExecutionHeader execution={execution}>
        {flowButton}
        <Button variant="secondary" onClick={() => window.print()} className="print:hidden">
          <Printer className="h-4 w-4" /> Print / PDF
        </Button>
        <Button onClick={() => download(`analysis-report-${id.slice(0, 8)}.md`, reportToMarkdown(execution, report))} className="print:hidden">
          <Download className="h-4 w-4" /> Download Markdown
        </Button>
      </ExecutionHeader>

      <div className="flex flex-wrap gap-x-6 gap-y-1 text-[13px] text-slate-500">
        <span>Generated {formatDateTime(report.generated_at)}</span>
        {execution.duration_seconds != null && <span>Processing time {formatDuration(execution.duration_seconds)}</span>}
        <span>4 specialist agents over A2A · aggregated by the {ORCHESTRATOR.name}</span>
      </div>

      {unavailable.length > 0 && (
        <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <FileWarning className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            Partial report: {unavailable.map((s) => s.title).join(", ")} {unavailable.length === 1 ? "is" : "are"} unavailable because an agent did not
            complete. The remaining sections were produced with the context that was available.
          </span>
        </div>
      )}

      <Card className="overflow-hidden">
        <div className="bg-gradient-to-br from-indigo-600 to-violet-600 px-6 py-5 text-white">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-indigo-100">
            <Sparkles className="h-4 w-4" /> Executive summary
          </div>
          <p className="mt-2 max-w-5xl text-[15px] leading-relaxed">{rec.executive_summary}</p>
          {rec.generated_by && <p className="mt-2 text-xs text-indigo-200">Synthesised by {rec.generated_by}</p>}
        </div>
        <div className="bg-slate-50/60 p-4">
          <Highlights h={report.highlights || {}} />
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        <div className="hidden lg:block">
          <Toc sections={report.sections} active={active} />
        </div>
        <div className="space-y-6">
          {report.sections.map((s, i) => (
            <Section key={s.id} section={s} index={i} />
          ))}
        </div>
      </div>
      <ErrorBanner error={error} />
    </div>
  );
}
