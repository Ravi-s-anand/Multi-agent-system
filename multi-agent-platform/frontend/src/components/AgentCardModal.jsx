import { useEffect, useState } from "react";
import { api } from "../api/client";
import { ErrorBanner, Modal, Spinner } from "./ui";

/** Shows the raw A2A Agent Card (served by the agent at /.well-known/agent-card.json, proxied via backend). */
export default function AgentCardModal({ agentKey, agentName, onClose }) {
  const [card, setCard] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!agentKey) return;
    setCard(null);
    setError(null);
    api.agentCard(agentKey).then(setCard).catch(setError);
  }, [agentKey]);

  const iface = card?.supportedInterfaces?.[0];
  return (
    <Modal open={Boolean(agentKey)} onClose={onClose} title={`A2A Agent Card — ${agentName}`} subtitle="GET /.well-known/agent-card.json" wide>
      <div className="space-y-4 p-5">
        <ErrorBanner error={error} />
        {!card && !error && (
          <div className="flex justify-center py-10">
            <Spinner />
          </div>
        )}
        {card && (
          <>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <Fact label="Protocol" value={`A2A ${iface?.protocolVersion ?? "?"}`} />
              <Fact label="Binding" value={iface?.protocolBinding ?? "?"} />
              <Fact label="Endpoint" value={iface?.url ?? "?"} mono />
            </div>
            <div>
              <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Advertised skills</div>
              {(card.skills || []).map((s) => (
                <div key={s.id} className="rounded-xl border border-slate-200 p-3">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-900">{s.name}</span>
                    <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">{s.id}</code>
                  </div>
                  <p className="mt-1 text-sm text-slate-600">{s.description}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {(s.tags || []).map((t) => (
                      <span key={t} className="rounded-full bg-indigo-50 px-2 py-0.5 text-xs text-indigo-700">
                        {t}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <div>
              <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Raw JSON</div>
              <pre className="thin-scroll max-h-80 overflow-auto rounded-xl bg-slate-900 p-4 font-mono text-xs leading-relaxed text-slate-100">
                {JSON.stringify(card, null, 2)}
              </pre>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}

function Fact({ label, value, mono }) {
  return (
    <div className="rounded-xl bg-slate-50 px-3 py-2 ring-1 ring-inset ring-slate-200">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</div>
      <div className={`truncate text-sm text-slate-800 ${mono ? "font-mono text-xs leading-5" : ""}`} title={value}>
        {value}
      </div>
    </div>
  );
}
