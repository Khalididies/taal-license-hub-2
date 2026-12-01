import { get, post } from "../api";
import { Async, Card, confirmChange, DataTable, fmtDateTime, Kpi, Notice, ProgressBar, useAction, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId, useSession } from "../session";

/** Screen 4: real-time seat utilization and the idle seat detector. */
export default function Utilization() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const { canManage } = useSession();
  const state = useAsync(() => get(`/api/orgs/${orgId}/utilization`), [orgId]);
  const a = useAction();

  return (
    <>
      <div className="row between">
        <h1>{t("navUtilization")}</h1>
        <button className="btn small secondary" onClick={() => void state.reload()}>{t("refresh")}</button>
      </div>
      <Async state={state}>
        {(u) => {
          const max = Math.max(1, ...u.timeline.map((b: any) => Math.max(b.logins, b.steps)));
          return (
            <>
              <Card title={t("utilization")}>
                <div className="row between" style={{ marginBottom: ".4rem" }}>
                  <strong style={{ fontSize: "1.6rem" }}>{u.utilization_pct}%</strong>
                  <span className="muted">{u.active_seats} / {u.total_seats} {t("seats").toLowerCase()}</span>
                </div>
                <ProgressBar pct={u.utilization_pct} label={t("utilization")} />
                <div className="kpis" style={{ marginTop: ".8rem" }}>
                  <Kpi label={t("kpiActive")} value={u.assigned_seats} />
                  <Kpi label={t("idleSeats")} value={u.idle_seats} />
                </div>
              </Card>

              <Card title={t("idleSeats")}>
                <p className="muted small">{t("idleDays", { n: u.idle_days })}</p>
                {a.error && <Notice tone="bad">{a.error}</Notice>}
                <DataTable
                  empty={t("noIdle")}
                  rows={u.idle_seats_list}
                  rowKey={(r: any) => r.seat_id}
                  columns={[
                    { header: t("worker"), cell: (r: any) => <strong>{r.worker}</strong> },
                    { header: t("jobRole"), cell: (r: any) => r.job_role ?? "—" },
                    { header: t("contract"), cell: (r: any) => r.contract_key },
                    { header: t("lastActive"), cell: (r: any) => (r.last_active_at ? fmtDateTime(r.last_active_at) : t("neverSeen")) },
                    { header: t("daysIdle"), cell: (r: any) => r.days_idle },
                    {
                      header: t("actions"), className: "actions",
                      cell: (r: any) => canManage ? (
                        <button className="btn small" disabled={a.busy} onClick={async () => {
                          if (!confirmChange(t("confirmChange"))) return;
                          const ok = await a.run(() => post(`/api/seats/${r.seat_id}/reclaim`));
                          if (ok) void state.reload();
                        }}>{t("reclaim")}</button>
                      ) : null,
                    },
                  ]}
                />
              </Card>

              <Card title={t("timeline")}>
                <div className="bars" role="img" aria-label={`${t("logins")}: ${u.timeline.reduce((s: number, b: any) => s + b.logins, 0)}, ${t("steps")}: ${u.timeline.reduce((s: number, b: any) => s + b.steps, 0)}`}>
                  {u.timeline.map((b: any) => (
                    <span key={b.hour} title={`${new Date(b.hour + "Z").getHours()}:00 · ${b.logins} / ${b.steps}`} style={{ height: `${(Math.max(b.logins, b.steps) / max) * 100}%`, background: b.logins >= b.steps ? undefined : "#e0a030" }} />
                  ))}
                </div>
                <div className="legend">
                  <span>■ {t("logins")}</span><span style={{ color: "#e0a030" }}>■ {t("steps")}</span>
                </div>
              </Card>

              <Card title={t("byDepartment")}>
                <DataTable
                  rows={u.by_department}
                  rowKey={(r: any) => r.department}
                  columns={[
                    { header: t("department"), cell: (r: any) => r.department },
                    { header: t("worker"), cell: (r: any) => r.active_workers },
                  ]}
                />
              </Card>
            </>
          );
        }}
      </Async>
    </>
  );
}
