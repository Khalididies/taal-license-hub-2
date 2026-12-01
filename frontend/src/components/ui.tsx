import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "../api";
import { useI18n } from "../i18n";

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const run = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await fnRef.current());
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }, []);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { void run(); }, deps);
  return { data, error, loading, reload: run, setData };
}

export function Loading() {
  const { t } = useI18n();
  return <p className="muted" role="status">{t("loading")}</p>;
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const { t } = useI18n();
  return (
    <div className="notice bad" role="alert">
      {message} {onRetry && <button className="btn small secondary" onClick={onRetry}>{t("retry")}</button>}
    </div>
  );
}

export function Async<T>({ state, children }: { state: ReturnType<typeof useAsync<T>>; children: (data: T) => ReactNode }) {
  if (state.error) return <ErrorBox message={state.error} onRetry={state.reload} />;
  if (!state.data) return <Loading />;
  return <>{children(state.data)}</>;
}

export function Card({ title, children, actions }: { title?: string; children: ReactNode; actions?: ReactNode }) {
  return (
    <section className="card">
      {(title || actions) && (
        <div className="row between" style={{ marginBottom: ".5rem" }}>
          {title && <h2 style={{ margin: 0 }}>{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function Kpi({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="kpi">
      <div className="v">{value}</div>
      <div className="l">{label}</div>
    </div>
  );
}

const STATUS_TONE: Record<string, string> = {
  active: "ok", approved: "ok", issued: "ok", expiring: "warn", pending: "warn", pending_po: "warn",
  expired: "bad", suspended: "bad", rejected: "bad", void: "bad",
};

export function StatusPill({ status, label }: { status: string; label?: string }) {
  const { t } = useI18n();
  const text = label ?? t("status" + status.charAt(0).toUpperCase() + status.slice(1));
  const shown = text.startsWith("status") ? status : text;
  return <span className={`pill ${STATUS_TONE[status] ?? ""}`}>{shown}</span>;
}

export type Column<R> = { header: string; cell: (row: R) => ReactNode; className?: string };

/** A table on wide screens, a stack of cards on phones (each cell carries its label). */
export function DataTable<R>({ columns, rows, rowKey, empty }: { columns: Column<R>[]; rows: R[]; rowKey: (r: R) => string | number; empty?: string }) {
  if (!rows.length) return <p className="muted">{empty ?? "—"}</p>;
  return (
    <table className="rt">
      <thead>
        <tr>{columns.map((c) => <th key={c.header} scope="col">{c.header}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={rowKey(r)}>
            {columns.map((c) => <td key={c.header} data-label={c.header} className={c.className}>{c.cell(r)}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <span className="muted small">{hint}</span>}
    </label>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "ok" | "bad" | ""; children: ReactNode }) {
  return <div className={`notice ${tone}`} role={tone === "bad" ? "alert" : "status"}>{children}</div>;
}

export function ProgressBar({ pct, label }: { pct: number; label: string }) {
  const v = Math.max(0, Math.min(100, pct));
  return (
    <div className="bar" role="progressbar" aria-valuenow={v} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
      <span style={{ width: `${v}%` }} />
    </div>
  );
}

export const money = (n: number | null | undefined, currency = "USD") =>
  n == null ? "—" : new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 2 }).format(n);

export const fmtDate = (iso: string | null | undefined) => {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? iso + "T00:00:00" : iso);
  return isNaN(d.getTime()) ? iso : d.toLocaleDateString();
};
export const fmtDateTime = (iso: string | null | undefined) => {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z");
  return isNaN(d.getTime()) ? iso : d.toLocaleString([], { dateStyle: "short", timeStyle: "short" });
};

export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const run = async <T,>(fn: () => Promise<T>, success?: string): Promise<T | undefined> => {
    setBusy(true); setError(null); setOk(null);
    try {
      const r = await fn();
      if (success) setOk(success);
      return r;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, ok, run, clear: () => { setError(null); setOk(null); } };
}

/** Asks before anything that changes who can use the app. */
export function confirmChange(message: string): boolean {
  return window.confirm(message);
}
