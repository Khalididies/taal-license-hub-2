import { Link, useParams } from "react-router-dom";
import { get } from "../api";
import { Async, Card, fmtDateTime, Kpi, ProgressBar, StatusPill, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useSession } from "../session";

export function SourceNote({ meta }: { meta: any }) {
  const { t } = useI18n();
  return (
    <p className="muted small">
      {t("liveSource")} · {t("updated")} {fmtDateTime(meta.fetched_at)} {meta.cached ? t("cached") : ""}
    </p>
  );
}

/** Mobile dashboard: the TA'AL accounts this organization can view. The phone only talks to our server. */
export default function Accounts() {
  const { t } = useI18n();
  const { search } = useSession();
  const state = useAsync(() => get("/api/taal/accounts"), []);
  const q = search.trim().toLowerCase();

  return (
    <>
      <div className="row between">
        <h1>{t("navSites")}</h1>
        <button className="btn small secondary" onClick={() => void state.reload()}>{t("refresh")}</button>
      </div>
      <p className="muted">{t("sitesIntro")}</p>
      <Async state={state}>
        {(d) => {
          const rows = d.accounts.filter((a: any) => !q || `${a.name} ${a.region ?? ""} ${a.plan ?? ""}`.toLowerCase().includes(q));
          return (
            <>
              <SourceNote meta={d} />
              {!rows.length && <p className="muted">{t("noAccounts")}</p>}
              {rows.map((a: any) => (
                <Link key={a.id} to={`/accounts/${encodeURIComponent(a.id)}`} className="card acct">
                  <div className="row between">
                    <strong>{a.name}</strong>
                    <StatusPill status={a.status} />
                  </div>
                  <div className="muted small">{[a.region, a.plan].filter(Boolean).join(" · ")}</div>
                  <div style={{ margin: ".5rem 0 .25rem" }}>
                    <ProgressBar pct={a.seats_total ? (a.seats_active * 100) / a.seats_total : 0} label={t("workersActive", { a: a.seats_active, t: a.seats_total })} />
                  </div>
                  <div className="row between small">
                    <span>{t("workersActive", { a: a.seats_active, t: a.seats_total })}</span>
                    <span className="muted">{fmtDateTime(a.last_active_at)}</span>
                  </div>
                </Link>
              ))}
              <p className="muted small">{t("readOnlyNote")}</p>
            </>
          );
        }}
      </Async>
    </>
  );
}

export function AccountDetail() {
  const { t } = useI18n();
  const { id } = useParams();
  const state = useAsync(() => get(`/api/taal/accounts/${encodeURIComponent(id ?? "")}`), [id]);
  return (
    <>
      <p><Link to="/accounts">← {t("back")}</Link></p>
      <Async state={state}>
        {(d) => {
          const a = d.account;
          const m = a.metrics ?? {};
          return (
            <>
              <div className="row between">
                <h1 style={{ margin: 0 }}>{a.name}</h1>
                <StatusPill status={a.status} />
              </div>
              <p className="muted">{[a.region, a.plan].filter(Boolean).join(" · ")}</p>
              <SourceNote meta={d} />
              <div className="kpis">
                <Kpi label={t("workersActive", { a: a.seats_active, t: a.seats_total })} value={`${a.seats_active}/${a.seats_total}`} />
                {"tasks_completed_7d" in m && <Kpi label={t("tasks7d")} value={m.tasks_completed_7d} />}
                {"avg_session_minutes" in m && <Kpi label={t("avgSession")} value={m.avg_session_minutes} />}
              </div>
              <Card title={t("recentActivity")}>
                {a.recent_activity.length ? (
                  <ul style={{ margin: 0, paddingInlineStart: "1.1rem" }}>
                    {a.recent_activity.map((e: any, i: number) => (
                      <li key={i}>{e.event} <span className="muted small">({fmtDateTime(e.at)})</span></li>
                    ))}
                  </ul>
                ) : <p className="muted">—</p>}
              </Card>
              <p className="muted small">{t("lastActive")}: {fmtDateTime(a.last_active_at)}</p>
            </>
          );
        }}
      </Async>
    </>
  );
}
