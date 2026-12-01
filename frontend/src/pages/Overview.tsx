import { Link } from "react-router-dom";
import { get } from "../api";
import { Async, Card, fmtDateTime, Kpi, StatusPill, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { SourceNote } from "./Accounts";

type Site = {
  id: string; name: string; status: string; seats_total: number; seats_active: number;
  last_active_at: string | null; tasks_completed_7d: number;
};

/** Home: totals across the TA'AL sites this person can see, all live from TA'AL's API. */
export default function Overview() {
  const { t } = useI18n();
  const state = useAsync(() => get<{ accounts: Site[]; fetched_at: string; cached: boolean }>("/api/taal/accounts"), []);

  return (
    <>
      <div className="row between">
        <h1>{t("navOverview")}</h1>
        <button className="btn small secondary" onClick={() => void state.reload()}>{t("refresh")}</button>
      </div>
      <Async state={state}>
        {(d) => {
          const sites = d.accounts;
          const sum = (f: (s: Site) => number) => sites.reduce((n, s) => n + f(s), 0);
          const workers = sum((s) => s.seats_total);
          const active = sum((s) => s.seats_active);
          const busiest = [...sites]
            .filter((s) => s.tasks_completed_7d > 0 || s.seats_active > 0)
            .sort((a, b) => b.tasks_completed_7d - a.tasks_completed_7d || b.seats_active - a.seats_active)
            .slice(0, 10);
          return (
            <>
              <SourceNote meta={d} />
              <div className="kpis">
                <Kpi label={t("totalSites")} value={sites.length} />
                <Kpi label={t("totalWorkers")} value={workers} />
                <Kpi label={t("activeWorkers14d")} value={active} />
                <Kpi label={t("tasks7d")} value={sum((s) => s.tasks_completed_7d)} />
              </div>
              <Card title={t("mostActiveSites")}>
                {busiest.length ? busiest.map((s) => (
                  <Link key={s.id} to={`/accounts/${encodeURIComponent(s.id)}`} className="row between" style={{ minHeight: 44, textDecoration: "none", color: "inherit" }}>
                    <span><strong>{s.name}</strong> <span className="muted small">{fmtDateTime(s.last_active_at)}</span></span>
                    <span className="row">
                      <span className="small">{t("workersActive", { a: s.seats_active, t: s.seats_total })} · {t("tasksCount", { n: s.tasks_completed_7d })}</span>
                      <StatusPill status={s.status} />
                    </span>
                  </Link>
                )) : <p className="muted">{t("noRecentActivity")}</p>}
              </Card>
              <p className="muted small">{t("activeDefinition")}</p>
            </>
          );
        }}
      </Async>
    </>
  );
}
