import { useState } from "react";
import { get, post } from "../api";
import { Async, Card, confirmChange, DataTable, Field, fmtDateTime, Notice, useAction, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId, useSession } from "../session";
import { flattenDepartments } from "./Dashboard";

function Tree({ nodes }: { nodes: any[] }) {
  return (
    <ul>
      {nodes.map((n) => (
        <li key={n.id}>
          {n.name} {n.seats > 0 && <span className="pill">{n.seats}</span>}
          {n.children.length > 0 && <Tree nodes={n.children} />}
        </li>
      ))}
    </ul>
  );
}

function RowActions({ w, workers, licenses, depts, done }: { w: any; workers: any[]; licenses: any[]; depts: { id: number; name: string }[]; done: () => void }) {
  const { t } = useI18n();
  const { canManage } = useSession();
  const a = useAction();
  const [open, setOpen] = useState(false);
  const [target, setTarget] = useState("");
  const [dept, setDept] = useState("");
  const [lic, setLic] = useState("");
  if (!canManage) return null;

  const run = async (fn: () => Promise<unknown>, ask = true) => {
    if (ask && !confirmChange(t("confirmChange"))) return;
    const r = await a.run(fn);
    if (r !== undefined) { setOpen(false); done(); }
  };
  const free = licenses.filter((l) => l.status === "active" || l.status === "expiring").filter((l) => l.seats_used < l.seats);

  if (!w.seat_id) {
    return (
      <div className="row">
        <select aria-label={t("pickLicense")} value={lic} onChange={(e) => setLic(e.target.value)} style={{ width: "auto", minHeight: 36 }}>
          <option value="">{t("pickLicense")}</option>
          {free.map((l) => <option key={l.id} value={l.id}>{l.contract_key} ({l.seats - l.seats_used})</option>)}
        </select>
        <button className="btn small" disabled={!lic || a.busy} onClick={() => run(() => post(`/api/licenses/${lic}/seats`, { worker_id: w.id }), false)}>{t("assign")}</button>
        {a.error && <span className="muted small" role="alert">{a.error}</span>}
      </div>
    );
  }
  return (
    <div>
      <button className="btn small secondary" aria-expanded={open} onClick={() => setOpen(!open)}>{t("manage")}</button>
      {open && (
        <div className="card" style={{ marginTop: ".5rem", textAlign: "start" }}>
          {a.error && <Notice tone="bad">{a.error}</Notice>}
          <button className="btn small danger" disabled={a.busy} onClick={() => run(() => post(`/api/seats/${w.seat_id}/revoke`))}>{t("revoke")}</button>
          <hr />
          <Field label={t("reassign")}>
            <select value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="">{t("pickWorker")}</option>
              {workers.filter((x) => !x.seat_id).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
          </Field>
          <button className="btn small" disabled={!target || a.busy} onClick={() => run(() => post(`/api/seats/${w.seat_id}/reassign`, { worker_id: Number(target) }))}>{t("reassign")}</button>
          <hr />
          <Field label={t("transfer")}>
            <select value={dept} onChange={(e) => setDept(e.target.value)}>
              <option value="">{t("pickDept")}</option>
              {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </Field>
          <Field label={t("moveSeat")}>
            <select value={lic} onChange={(e) => setLic(e.target.value)}>
              <option value="">—</option>
              {free.filter((l) => l.id !== w.license_id).map((l) => <option key={l.id} value={l.id}>{l.contract_key} ({l.seats - l.seats_used})</option>)}
            </select>
          </Field>
          <button className="btn small" disabled={!dept || a.busy} onClick={() => run(() => post(`/api/seats/${w.seat_id}/transfer`, { department_id: Number(dept), license_id: lic ? Number(lic) : null }))}>{t("transfer")}</button>
        </div>
      )}
    </div>
  );
}

/** Screen 3: seat allocation and department mapping. */
export default function Seats() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const { search, canManage } = useSession();
  const [deptFilter, setDeptFilter] = useState("");
  const [onlyFree, setOnlyFree] = useState(false);
  const [limit, setLimit] = useState(50);
  const tree = useAsync(() => get<any[]>(`/api/orgs/${orgId}/departments`), [orgId]);
  const workers = useAsync(() => get<any[]>(`/api/orgs/${orgId}/workers${deptFilter ? `?department_id=${deptFilter}` : ""}`), [orgId, deptFilter]);
  const portfolio = useAsync(() => get(`/api/orgs/${orgId}/portfolio`), [orgId]);
  const reload = () => { void workers.reload(); void portfolio.reload(); };
  const depts = flattenDepartments(tree.data ?? []);
  const q = search.trim().toLowerCase();

  // add worker + import
  const [wName, setWName] = useState("");
  const [wRole, setWRole] = useState("");
  const [wDept, setWDept] = useState("");
  const [csv, setCsv] = useState("");
  const add = useAction();
  const imp = useAction();

  return (
    <>
      <h1>{t("navSeats")}</h1>
      <div className="grid two">
        <Card title={t("deptTree")}>
          <div className="tree"><Async state={tree}>{(d) => <Tree nodes={d} />}</Async></div>
        </Card>

        {canManage && (
          <Card title={t("importRoster")}>
            <p className="muted small">{t("importHelp")}</p>
            <Field label={t("chooseCsv")}>
              <input type="file" accept=".csv,text/csv" onChange={async (e) => { const f = e.target.files?.[0]; if (f) setCsv(await f.text()); }} />
            </Field>
            <textarea aria-label="CSV" value={csv} onChange={(e) => setCsv(e.target.value)} placeholder={"name,job_role,department,device_id"} />
            {imp.error && <Notice tone="bad">{imp.error}</Notice>}
            {imp.ok && <Notice tone="ok">{imp.ok}</Notice>}
            <button className="btn" style={{ marginTop: ".5rem" }} disabled={!csv.trim() || imp.busy} onClick={async () => {
              if (!confirmChange(t("confirmChange"))) return;
              const r = await imp.run(() => post(`/api/orgs/${orgId}/workers/import`, { csv }));
              if (r) { imp.run(async () => null, `${r.imported} / ${r.seats_assigned} ${t("seats").toLowerCase()}` + (r.notes.length ? ` · ${r.notes.map((n: any) => `L${n.line}: ${n.reason}`).join("; ")}` : "")); setCsv(""); reload(); }
            }}>{t("importNow")}</button>
          </Card>
        )}
      </div>

      {canManage && (
        <Card title={t("addWorker")}>
          {add.error && <Notice tone="bad">{add.error}</Notice>}
          <div className="grid two">
            <Field label={t("name")}><input type="text" value={wName} onChange={(e) => setWName(e.target.value)} /></Field>
            <Field label={t("jobRole")}><input type="text" value={wRole} onChange={(e) => setWRole(e.target.value)} /></Field>
            <Field label={t("department")}>
              <select value={wDept} onChange={(e) => setWDept(e.target.value)}>
                <option value="">—</option>
                {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </Field>
          </div>
          <button className="btn" disabled={!wName.trim() || add.busy} onClick={async () => {
            const r = await add.run(() => post(`/api/orgs/${orgId}/workers`, { name: wName, job_role: wRole || null, department_id: wDept ? Number(wDept) : null }));
            if (r) { setWName(""); setWRole(""); reload(); }
          }}>{t("add")}</button>
        </Card>
      )}

      <Card
        title={t("workerSeatTable")}
        actions={
          <div className="row">
            <select aria-label={t("department")} value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)} style={{ width: "auto" }}>
              <option value="">{t("allDepartments")}</option>
              {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
            <label className="check"><input type="checkbox" checked={onlyFree} onChange={(e) => setOnlyFree(e.target.checked)} />{t("noSeat")}</label>
          </div>
        }
      >
        <Async state={workers}>
          {(all) => {
            const rows = all.filter((w) => (!onlyFree || !w.seat_id) && (!q || `${w.name} ${w.job_role ?? ""} ${w.contract_key ?? ""}`.toLowerCase().includes(q)));
            const lics = portfolio.data?.licenses ?? [];
            return (
              <>
                <DataTable
                  rows={rows.slice(0, limit)}
                  rowKey={(w: any) => w.id}
                  columns={[
                    { header: t("worker"), cell: (w: any) => <strong>{w.name}</strong> },
                    { header: t("jobRole"), cell: (w: any) => w.job_role ?? "—" },
                    { header: t("contract"), cell: (w: any) => w.contract_key ?? <span className="pill">{t("noSeat")}</span> },
                    { header: t("device"), cell: (w: any) => w.device_id ?? "—" },
                    { header: t("lastActive"), cell: (w: any) => <>{fmtDateTime(w.last_active_at)} {w.idle && <span className="pill warn">idle</span>}</> },
                    { header: t("actions"), className: "actions", cell: (w: any) => <RowActions w={w} workers={all} licenses={lics} depts={depts} done={reload} /> },
                  ]}
                />
                {rows.length > limit && <button className="btn secondary" style={{ marginTop: ".6rem" }} onClick={() => setLimit(limit + 50)}>{t("next")} ({rows.length - limit})</button>}
              </>
            );
          }}
        </Async>
      </Card>
    </>
  );
}
