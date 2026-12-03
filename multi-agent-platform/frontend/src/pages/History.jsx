import { ChevronLeft, ChevronRight, FileSearch, History as HistoryIcon, PlusCircle, RefreshCw, Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import ExecutionTable from "../components/ExecutionTable";
import { Button, Card, CardHeader, EmptyState, ErrorBanner, Spinner } from "../components/ui";
import { usePolling } from "../hooks/usePolling";

const PAGE_SIZE = 15;
const FILTERS = [
  ["", "All"],
  ["COMPLETED", "Completed"],
  ["PARTIAL", "Partial"],
  ["FAILED", "Failed"],
  ["RUNNING", "Running"],
];

export default function History() {
  const navigate = useNavigate();
  // Filters live in the URL so a filtered view survives reloads and the browser Back button.
  const [params, setParams] = useSearchParams();
  const status = params.get("status") || "";
  const search = params.get("q") || "";
  const page = Math.max(0, Number.parseInt(params.get("page") || "0", 10) || 0);
  const [draft, setDraft] = useState(search);

  // Follow external changes to the query (Back button, "Clear filters") without fighting the user's typing.
  useEffect(() => setDraft((d) => (d.trim() === search ? d : search)), [search]);

  const update = (changes) => {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([k, v]) => (v ? next.set(k, String(v)) : next.delete(k)));
    if (!("page" in changes)) next.delete("page");
    setParams(next, { replace: true });
  };

  // Debounce typing into the search box.
  useEffect(() => {
    if (draft.trim() === search) return undefined;
    const t = setTimeout(() => update({ q: draft.trim() }), 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft]);

  const { data, error, loading, refresh } = usePolling(
    () => api.executions({ limit: PAGE_SIZE, offset: page * PAGE_SIZE, status, search }),
    5000,
    [status, search, page],
  );
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const filtered = Boolean(status || search);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Execution history</h1>
          <p className="mt-1 text-sm text-slate-500">Every analysis is stored in PostgreSQL with its agent responses, A2A task ids, logs and final report.</p>
        </div>
        <Button onClick={() => navigate("/new")}>
          <PlusCircle className="h-4 w-4" /> New analysis
        </Button>
      </div>

      <Card>
        <CardHeader
          title="Executions"
          subtitle={data ? `${total} ${filtered ? "matching" : "in total"}` : "Loading…"}
          icon={HistoryIcon}
          actions={
            <Button variant="ghost" onClick={refresh} title="Refresh">
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            </Button>
          }
        />
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-5 py-3">
          <div className="relative min-w-64 flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              maxLength={200}
              placeholder="Search requirements…"
              aria-label="Search requirements"
              className="w-full rounded-lg border-0 bg-slate-50 py-2 pl-9 pr-9 text-sm text-slate-800 ring-1 ring-inset ring-slate-200 placeholder:text-slate-400 focus:bg-white focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
            {draft && (
              <button onClick={() => setDraft("")} className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-slate-400 hover:text-slate-600" aria-label="Clear search">
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
          <div className="flex rounded-lg bg-slate-100 p-0.5 text-sm font-medium">
            {FILTERS.map(([value, label]) => (
              <button
                key={label}
                onClick={() => update({ status: value })}
                className={`rounded-md px-3 py-1.5 ${status === value ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"}`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {data?.items?.length ? (
          <>
            <ExecutionTable items={data.items} />
            <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
              <span className="tabular-nums">
                {page * PAGE_SIZE + 1}–{page * PAGE_SIZE + data.items.length} of {total}
              </span>
              <div className="flex items-center gap-2">
                <Button variant="secondary" disabled={page === 0} onClick={() => update({ page: page - 1 })} aria-label="Previous page">
                  <ChevronLeft className="h-4 w-4" />
                </Button>
                <span className="tabular-nums">
                  Page {page + 1} / {pages}
                </span>
                <Button variant="secondary" disabled={page + 1 >= pages} onClick={() => update({ page: page + 1 })} aria-label="Next page">
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </div>
            </div>
          </>
        ) : loading && !data ? (
          <div className="flex justify-center py-12">
            <Spinner />
          </div>
        ) : filtered || page > 0 ? (
          <EmptyState
            icon={FileSearch}
            title="No matching executions"
            description="Try a different search term or status filter."
            action={
              <Button variant="secondary" onClick={() => { setDraft(""); setParams({}, { replace: true }); }}>
                Clear filters
              </Button>
            }
          />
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
        <ErrorBanner error={error} className="m-5" />
      </Card>
    </div>
  );
}
