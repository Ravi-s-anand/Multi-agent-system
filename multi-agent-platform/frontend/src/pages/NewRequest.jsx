import { ArrowRight, FileText, Lightbulb, Loader2, RotateCcw, Send, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import LiveTracker from "../components/LiveTracker";
import { Button, Card, CardHeader, ErrorBanner } from "../components/ui";
import { usePolling } from "../hooks/usePolling";
import { AGENTS, ORCHESTRATOR } from "../lib/agents";

const MAX = 8000;
const TERMINAL = ["COMPLETED", "PARTIAL", "FAILED"];

function validate(text) {
  const t = text.trim();
  if (t.length < 20) return "Please describe the requirement in at least 20 characters.";
  if (t.split(/\s+/).length < 4) return "Please use at least 4 words.";
  if (t.length > MAX) return `Please keep the requirement under ${MAX} characters.`;
  return null;
}

export default function NewRequest() {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [touched, setTouched] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState(null);
  const [executionId, setExecutionId] = useState(null);
  const [samples, setSamples] = useState([]);

  useEffect(() => {
    api.samples().then(setSamples).catch(() => setSamples([]));
  }, []);

  const tracking = usePolling(() => (executionId ? api.execution(executionId) : Promise.resolve(null)), 1000, [executionId], {
    enabled: Boolean(executionId),
  });
  const execution = tracking.data;
  const finished = execution && TERMINAL.includes(execution.execution_status);
  useEffect(() => {
    if (finished) tracking.refresh(); // final snapshot
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [finished]);

  const error = touched ? validate(text) : null;

  async function submit(e) {
    e.preventDefault();
    setTouched(true);
    if (validate(text)) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await api.analyze(text.trim());
      setExecutionId(res.execution_id);
    } catch (err) {
      setSubmitError(err);
    } finally {
      setSubmitting(false);
    }
  }

  function reset() {
    setExecutionId(null);
    setText("");
    setTouched(false);
  }

  return (
    <div className="space-y-6">
      <div>
        <div className="text-xs font-semibold uppercase tracking-wider text-indigo-600">Submit new request</div>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">New project analysis</h1>
        <p className="mt-1 text-sm text-slate-500">
          Describe a business requirement. The Master Orchestrator will delegate it to four specialist agents over A2A and consolidate their answers.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardHeader title="Business requirement" subtitle="Plain language is fine — include goals, constraints and context" icon={FileText} />
            <form onSubmit={submit} className="p-5">
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value.slice(0, MAX))}
                onBlur={() => setTouched(true)}
                disabled={Boolean(executionId)}
                rows={10}
                placeholder="e.g. Analyze the requirements for building an enterprise HR chatbot using RAG. Identify the architecture, technology stack, security considerations, implementation plan, and estimated risks."
                className={`w-full resize-y rounded-xl border bg-slate-50/50 px-4 py-3 text-[15px] leading-relaxed text-slate-800 outline-none transition placeholder:text-slate-400 focus:bg-white focus:ring-4 disabled:opacity-70 ${
                  error ? "border-rose-300 focus:ring-rose-100" : "border-slate-200 focus:border-indigo-400 focus:ring-indigo-100"
                }`}
              />
              <div className="mt-2 flex items-center justify-between text-xs">
                <span className="text-rose-600">{error}</span>
                <span className="tabular-nums text-slate-400">
                  {text.length.toLocaleString()} / {MAX.toLocaleString()}
                </span>
              </div>
              <ErrorBanner error={submitError} className="mt-3" />
              <div className="mt-4 flex items-center justify-end gap-3">
                {executionId ? (
                  <Button type="button" variant="secondary" onClick={reset} disabled={!finished}>
                    <RotateCcw className="h-4 w-4" /> New request
                  </Button>
                ) : (
                  <Button type="submit" disabled={submitting} className="px-5">
                    {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                    {submitting ? "Submitting…" : "Submit for analysis"}
                  </Button>
                )}
              </div>
            </form>
          </Card>

          {executionId && (
            <Card>
              <CardHeader
                title={finished ? "Execution finished" : "Execution in progress"}
                subtitle={finished ? "All agent responses have been aggregated" : "Agents are being called one after another over A2A"}
                icon={Sparkles}
                actions={
                  <>
                    <Button variant="secondary" onClick={() => navigate(`/executions/${executionId}`)}>
                      {finished ? "Execution flow" : "Open live view"} <ArrowRight className="h-4 w-4" />
                    </Button>
                    {finished && execution?.final_response && (
                      <Button onClick={() => navigate(`/executions/${executionId}/report`)}>
                        View report <ArrowRight className="h-4 w-4" />
                      </Button>
                    )}
                  </>
                }
              />
              <div className="p-5">
                {execution ? <LiveTracker execution={execution} /> : <div className="text-sm text-slate-500">Starting…</div>}
                <ErrorBanner error={execution?.error_message ? { message: execution.error_message } : null} className="mt-4" />
              </div>
            </Card>
          )}
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Sample requirements" subtitle="Click one to use it" icon={Lightbulb} />
            <div className="space-y-2 p-4">
              {samples.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  disabled={Boolean(executionId)}
                  onClick={() => {
                    setText(s.requirement);
                    setTouched(false);
                  }}
                  className="w-full rounded-xl border border-slate-200 p-3 text-left transition hover:border-indigo-300 hover:bg-indigo-50/40 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <div className="text-sm font-medium text-slate-800">{s.title}</div>
                  <div className="mt-0.5 line-clamp-2 text-xs text-slate-500">{s.requirement}</div>
                </button>
              ))}
              {!samples.length && <div className="text-sm text-slate-400">Samples unavailable</div>}
            </div>
          </Card>

          <Card>
            <CardHeader title="What happens next" icon={ORCHESTRATOR.icon} />
            <ol className="space-y-3 p-5 text-sm">
              <li className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-xs font-semibold text-white">0</span>
                <span className="text-slate-600">
                  <b className="text-slate-800">Orchestrator</b> discovers the agents by reading their A2A Agent Cards.
                </span>
              </li>
              {AGENTS.map((a, i) => (
                <li key={a.key} className="flex gap-3">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-slate-600">{i + 1}</span>
                  <span className="text-slate-600">
                    <b className="text-slate-800">{a.name}</b> — {a.role.toLowerCase()}.
                  </span>
                </li>
              ))}
              <li className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-xs font-semibold text-white">✓</span>
                <span className="text-slate-600">Responses are aggregated into one report and stored in PostgreSQL.</span>
              </li>
            </ol>
          </Card>
        </div>
      </div>
    </div>
  );
}
