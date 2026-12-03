import { AlertTriangle, CheckCircle2, CircleDashed, Clock3, Loader2, MinusCircle, XCircle } from "lucide-react";

export function Card({ className = "", children, ...props }) {
  return (
    <div className={`rounded-2xl border border-slate-200 bg-white shadow-sm ${className}`} {...props}>
      {children}
    </div>
  );
}

export function CardHeader({ title, subtitle, icon: Icon, actions }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-5 py-4">
      <div className="flex items-start gap-3">
        {Icon && (
          <div className="mt-0.5 rounded-lg bg-slate-100 p-2 text-slate-600">
            <Icon className="h-4 w-4" />
          </div>
        )}
        <div>
          <h2 className="text-[15px] font-semibold text-slate-900">{title}</h2>
          {subtitle && <p className="mt-0.5 text-[13px] text-slate-500">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}

const STATUS_STYLES = {
  PENDING: { cls: "bg-slate-100 text-slate-600 ring-slate-200", icon: Clock3, label: "Pending" },
  RUNNING: { cls: "bg-blue-50 text-blue-700 ring-blue-200", icon: Loader2, label: "Running", spin: true },
  COMPLETED: { cls: "bg-emerald-50 text-emerald-700 ring-emerald-200", icon: CheckCircle2, label: "Completed" },
  PARTIAL: { cls: "bg-amber-50 text-amber-700 ring-amber-200", icon: AlertTriangle, label: "Partial" },
  FAILED: { cls: "bg-rose-50 text-rose-700 ring-rose-200", icon: XCircle, label: "Failed" },
  SKIPPED: { cls: "bg-zinc-100 text-zinc-500 ring-zinc-200", icon: MinusCircle, label: "Skipped" },
  HEALTHY: { cls: "bg-emerald-50 text-emerald-700 ring-emerald-200", icon: CheckCircle2, label: "Healthy" },
  UNHEALTHY: { cls: "bg-rose-50 text-rose-700 ring-rose-200", icon: XCircle, label: "Unhealthy" },
  UNKNOWN: { cls: "bg-slate-100 text-slate-500 ring-slate-200", icon: CircleDashed, label: "Unknown" },
  UP: { cls: "bg-emerald-50 text-emerald-700 ring-emerald-200", icon: CheckCircle2, label: "Up" },
  UNREACHABLE: { cls: "bg-rose-50 text-rose-700 ring-rose-200", icon: XCircle, label: "Unreachable" },
};

export function StatusBadge({ status, size = "sm" }) {
  const s = STATUS_STYLES[status] || STATUS_STYLES.UNKNOWN;
  const Icon = s.icon;
  const pad = size === "lg" ? "px-3 py-1 text-sm" : "px-2 py-0.5 text-xs";
  return (
    <span className={`inline-flex items-center gap-1 rounded-full font-medium ring-1 ring-inset ${s.cls} ${pad}`}>
      <Icon className={`h-3.5 w-3.5 ${s.spin ? "animate-spin" : ""}`} />
      {s.label}
    </span>
  );
}

export function StatusDot({ status }) {
  const color =
    {
      HEALTHY: "bg-emerald-500",
      UP: "bg-emerald-500",
      COMPLETED: "bg-emerald-500",
      RUNNING: "bg-blue-500",
      PARTIAL: "bg-amber-500",
      UNHEALTHY: "bg-rose-500",
      UNREACHABLE: "bg-rose-500",
      FAILED: "bg-rose-500",
      SKIPPED: "bg-zinc-300",
    }[status] || "bg-slate-300";
  const live = ["HEALTHY", "UP", "RUNNING"].includes(status);
  return (
    <span className="relative inline-flex h-2.5 w-2.5">
      {live && <span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-50 ${color}`} />}
      <span className={`relative inline-flex h-2.5 w-2.5 rounded-full ${color}`} />
    </span>
  );
}

export function Button({ variant = "primary", className = "", children, ...props }) {
  const styles = {
    primary: "bg-indigo-600 text-white shadow-sm hover:bg-indigo-500 disabled:bg-indigo-300",
    secondary: "bg-white text-slate-700 ring-1 ring-inset ring-slate-200 hover:bg-slate-50 disabled:text-slate-400",
    ghost: "text-slate-600 hover:bg-slate-100 disabled:text-slate-300",
  }[variant];
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed ${styles} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}

export function Spinner({ className = "h-5 w-5" }) {
  return <Loader2 className={`animate-spin text-slate-400 ${className}`} />;
}

export function ErrorBanner({ error, className = "" }) {
  if (!error) return null;
  return (
    <div className={`flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 ${className}`}>
      <XCircle className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{error.message || String(error)}</span>
    </div>
  );
}

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      {Icon && (
        <div className="mb-3 rounded-full bg-slate-100 p-3 text-slate-400">
          <Icon className="h-6 w-6" />
        </div>
      )}
      <p className="font-medium text-slate-700">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Modal({ open, onClose, title, subtitle, children, wide = false }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-sm" onClick={onClose}>
      <div
        className={`flex max-h-[85vh] w-full flex-col overflow-hidden rounded-2xl bg-white shadow-2xl ${wide ? "max-w-4xl" : "max-w-2xl"}`}
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
      >
        <div className="flex items-start justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h3 className="font-semibold text-slate-900">{title}</h3>
            {subtitle && <p className="text-sm text-slate-500">{subtitle}</p>}
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600" aria-label="Close">
            <XCircle className="h-5 w-5" />
          </button>
        </div>
        <div className="thin-scroll overflow-auto">{children}</div>
      </div>
    </div>
  );
}
