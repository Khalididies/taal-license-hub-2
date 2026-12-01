import { useState } from "react";
import { Link } from "react-router-dom";
import { get } from "../api";
import { Async, Card, DataTable, fmtDate, Kpi, money, StatusPill, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId, useSession } from "../session";

export function flattenDepartments(nodes: any[], depth = 0): { id: number; name: string }[] {
  return nodes.flatMap((n) => [{ id: n.id, name: " ".repeat(depth) + n.name }, ...flattenDepartments(n.children ?? [], depth + 1)]);
}

/** Screen 1: license portfolio and renewal dashboard. */
export default function Dashboard() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const { search } = useSession();
  const [dept, setDept] = useState("");
  const data = useAsync(() => get(`/api/orgs/${orgId}/portfolio${dept ? `?department_id=${dept}` : ""}`), [orgId, dept]);
  const depts = useAsync(() => get<any[]>(`/api/orgs/${orgId}/departments`), [orgId]);
  const q = search.trim().toLowerCase();

  return (
    <>
      <h1>{t("navPortfolio")}</h1>
      <Async state={data}>
        {(d) => {
          const k = d.kpis;
          const rows = d.licenses.filter((r: any) => !q || `${r.contract_key} ${r.department ?? ""} ${r.tier}`.toLowerCase().includes(q));
          return (
            <>
              <div className="kpis">
                <Kpi label={t("kpiTotal")} value={k.total_seats} />
                <Kpi label={t("kpiActive")} value={k.assigned_seats} />
                <Kpi label={t("kpiBuffer")} value={k.buffer_seats} />
                <Kpi label={t("kpiExpiry")} value={k.days_to_expiration ?? "—"} />
                <Kpi label={t("kpiAnnual")} value={money(k.annual_recurring_investment)} />
              </div>
              <Card title={t("quickActions")}>
                <div className="row">
                  <Link className="btn" to="/purchase">{t("purchaseSeats")}</Link>
                  <Link className="btn secondary" to="/renewal">{t("renewTier")}</Link>
                  <a className="btn secondary" href={`/api/orgs/${orgId}/ada-report.pdf`}>{t("exportAda")}</a>
                </div>
              </Card>
              <Card
                title={t("navPortfolio")}
                actions={
                  <select aria-label={t("department")} value={dept} onChange={(e) => setDept(e.target.value)} style={{ width: "auto" }}>
                    <option value="">{t("allDepartments")}</option>
                    {flattenDepartments(depts.data ?? []).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                  </select>
                }
              >
                <DataTable
                  rows={rows}
                  rowKey={(r: any) => r.id}
                  columns={[
                    { header: t("contract"), cell: (r: any) => <strong>{r.contract_key}</strong> },
                    { header: t("hub"), cell: (r: any) => r.department ?? "—" },
                    { header: t("tier"), cell: (r: any) => r.tier },
                    { header: t("seats"), cell: (r: any) => `${r.seats_used} / ${r.seats}` },
                    { header: t("expiration"), cell: (r: any) => fmtDate(r.expiry_date) },
                    { header: t("status"), cell: (r: any) => <StatusPill status={r.status} /> },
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
