import { Maximize2, X } from "lucide-react";
import { useEffect, useId, useState } from "react";

let mermaidPromise;
function loadMermaid() {
  // Lazy-load: mermaid is large and only needed when a diagram is shown.
  mermaidPromise ??= import("mermaid").then(({ default: mermaid }) => {
    mermaid.initialize({ startOnLoad: false, theme: "neutral", securityLevel: "strict", fontFamily: "Inter, Segoe UI, sans-serif" });
    return mermaid;
  });
  return mermaidPromise;
}

export default function MermaidDiagram({ code }) {
  const id = `mmd-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const [svg, setSvg] = useState(null);
  const [failed, setFailed] = useState(false);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    loadMermaid()
      .then((mermaid) => mermaid.render(id, code))
      .then(({ svg }) => !cancelled && setSvg(svg))
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
    };
  }, [code, id]);

  if (failed) {
    return <pre className="my-3 overflow-x-auto rounded-lg bg-slate-900 p-3 font-mono text-xs text-slate-100">{code}</pre>;
  }
  // Mermaid emits an inline max-width equal to its natural size, which shrinks wide LR flowcharts to an
  // unreadable thumbnail; stretch the SVG to the container instead (it keeps its aspect ratio).
  return (
    <div className="relative my-3 overflow-x-auto rounded-xl border border-slate-200 bg-white p-4">
      {svg ? (
        <>
          <div className="min-w-[720px] [&>svg]:!h-auto [&>svg]:!w-full [&>svg]:!max-w-full" dangerouslySetInnerHTML={{ __html: svg }} />
          <button
            onClick={() => setExpanded(true)}
            className="absolute right-2 top-2 rounded-lg bg-white/90 p-1.5 text-slate-500 ring-1 ring-inset ring-slate-200 hover:text-slate-800 print:hidden"
            title="Open full screen"
            aria-label="Open diagram full screen"
          >
            <Maximize2 className="h-4 w-4" />
          </button>
          {expanded && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-6 backdrop-blur-sm" onClick={() => setExpanded(false)}>
              <div className="relative max-h-full w-full max-w-[95vw] overflow-auto rounded-2xl bg-white p-6 shadow-2xl" onClick={(e) => e.stopPropagation()}>
                <button onClick={() => setExpanded(false)} className="absolute right-3 top-3 rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700" aria-label="Close">
                  <X className="h-5 w-5" />
                </button>
                <div className="[&>svg]:!h-auto [&>svg]:!w-full [&>svg]:!max-w-full" dangerouslySetInnerHTML={{ __html: svg }} />
              </div>
            </div>
          )}
        </>
      ) : (
        <div className="py-6 text-center text-sm text-slate-400">Rendering diagram…</div>
      )}
    </div>
  );
}
