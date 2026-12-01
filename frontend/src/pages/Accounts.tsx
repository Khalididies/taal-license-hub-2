import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { del, get, post } from "../api";
import { Async, Card, Field, fmtDateTime, Kpi, Notice, ProgressBar, StatusPill, useAction, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId, useSession } from "../session";

function SourceNote({ meta }: { meta: any }) {
  const { t } = useI18n();
  return meta.source === "sample" ? (
    <Notice tone="">{t("sampleBanner")}</Notice>
  ) : (
    <p className="muted small">
      {t("liveSource")} · {t("updated")} {fmtDateTime(meta.fetched_at)} {meta.cached ? t("cached") : ""}
    </p>
  );
}

/** Mobile dashboard: the TA'AL accounts this organization can view. The phone only talks to our server. */
export default function Accounts() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const { search, isStaff } = useSession();
  const state = useAsync(() => get("/api/taal/accounts"), [orgId]);
  const q = search.trim().toLowerCase();

  return (
    <>
      <div className="row between">
        <h1>{t("accounts")}</h1>
        <button className="btn small secondary" onClick={() => void state.reload()}>{t("refresh")}</button>
      </div>
      <p className="muted">{t("accountsIntro")}</p>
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
                    <ProgressBar pct={a.seats_total ? (a.seats_active * 100) / a.seats_total : 0} label={t("seatsActive", { a: a.seats_active, t: a.seats_total })} />
                  </div>
                  <div className="row between small">
                    <span>{t("seatsActive", { a: a.seats_active, t: a.seats_total })}</span>
                    <span className="muted">{fmtDateTime(a.last_active_at)}</span>
                  </div>
                </Link>
              ))}
              <p className="muted small">{t("readOnlyNote")}</p>
              {isStaff && <LinkManager accounts={d.accounts} />}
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
                <Kpi label={t("seatsActive", { a: a.seats_active, t: a.seats_total })} value={`${a.seats_active}/${a.seats_total}`} />
                {"tasks_completed_7d" in m && <Kpi label={t("tasks7d")} value={m.tasks_completed_7d} />}
                {"avg_session_minutes" in m && <Kpi label={t("avgSession")} value={m.avg_session_minutes} />}
                {"sos_events_30d" in m && <Kpi label={t("sos30d")} value={m.sos_events_30d} />}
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

/** TA'AL staff choose which TA'AL accounts each customer can see. */
function LinkManager({ accounts }: { accounts: any[] }) {
  const { t } = useI18n();
  const orgId = useOrgId();
  const links = useAsync(() => get<any[]>(`/api/orgs/${orgId}/taal-links`), [orgId]);
  const [pick, setPick] = useState("");
  const a = useAction();
  const nameOf = (id: string) => accounts.find((x) => x.id === id)?.name ?? id;
  const linked = new Set((links.data ?? []).map((l) => l.taal_account_id));

  return (
    <Card title={t("linkedAccounts")}>
      {a.error && <Notice tone="bad">{a.error}</Notice>}
      {(links.data ?? []).map((l) => (
        <div key={l.id} className="row between" style={{ minHeight: 44 }}>
          <span>{nameOf(l.taal_account_id)}</span>
          <button className="btn small secondary" onClick={async () => { await a.run(() => del(`/api/orgs/${orgId}/taal-links/${l.id}`)); void links.reload(); }}>{t("remove")}</button>
        </div>
      ))}
      <Field label={t("linkAccount")}>
        <div className="row">
          <select value={pick} onChange={(e) => setPick(e.target.value)} style={{ flex: 1 }}>
            <option value="">—</option>
            {accounts.filter((x) => !linked.has(x.id)).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </select>
          <button className="btn" disabled={!pick || a.busy} onClick={async () => { await a.run(() => post(`/api/orgs/${orgId}/taal-links`, { taal_account_id: pick })); setPick(""); void links.reload(); }}>{t("add")}</button>
        </div>
      </Field>
    </Card>
  );
}
