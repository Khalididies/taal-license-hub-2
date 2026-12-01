import { useEffect, useState } from "react";
import { del, get, patch, post } from "../api";
import { Async, Card, confirmChange, DataTable, Field, fmtDate, money, Notice, StatusPill, useAction, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId, useSession } from "../session";

/** Screen 5: payment methods, billing contact and tax, invoices and purchase orders. */
export default function Billing() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const { canManage, isStaff } = useSession();
  const billing = useAsync(() => get(`/api/orgs/${orgId}/billing`), [orgId]);
  const invoices = useAsync(() => get<any[]>(`/api/orgs/${orgId}/invoices`), [orgId]);
  const pos = useAsync(() => get<any[]>(`/api/orgs/${orgId}/purchase-orders`), [orgId]);

  const [form, setForm] = useState({ billing_contact_name: "", billing_contact_email: "", tax_id: "", vat_certificate_name: "" });
  const [kind, setKind] = useState("card");
  const [label, setLabel] = useState("");
  const [last4, setLast4] = useState("");
  const save = useAction();
  const pm = useAction();
  const renew = useAction();

  useEffect(() => {
    const b = billing.data;
    if (b) setForm({ billing_contact_name: b.billing_contact_name ?? "", billing_contact_email: b.billing_contact_email ?? "", tax_id: b.tax_id ?? "", vat_certificate_name: b.vat_certificate_name ?? "" });
  }, [billing.data]);

  return (
    <>
      <h1>{t("navBilling")}</h1>
      <Async state={billing}>
        {(b) => (
          <>
            <Notice tone="info">{t("noLivePayments")}</Notice>

            <Card title={t("paymentMethods")}>
              {pm.error && <Notice tone="bad">{pm.error}</Notice>}
              {b.payment_methods.map((m: any) => (
                <div key={m.id} className="row between" style={{ minHeight: 44 }}>
                  <span>{m.label} · {m.kind === "card" ? t("card") : t("ach")} ····{m.last4} {m.is_default && <span className="pill">default</span>}</span>
                  {canManage && <button className="btn small secondary" onClick={async () => { if (!confirmChange(t("confirmChange"))) return; await pm.run(() => del(`/api/orgs/${orgId}/payment-methods/${m.id}`)); void billing.reload(); }}>{t("remove")}</button>}
                </div>
              ))}
              {canManage && (
                <>
                  <hr />
                  <div className="grid two">
                    <Field label={t("kind")}>
                      <select value={kind} onChange={(e) => setKind(e.target.value)}>
                        <option value="card">{t("card")}</option>
                        <option value="ach">{t("ach")}</option>
                      </select>
                    </Field>
                    <Field label={t("name")}><input type="text" value={label} onChange={(e) => setLabel(e.target.value)} /></Field>
                    <Field label={t("last4")} hint={t("last4Note")}>
                      <input type="text" inputMode="numeric" maxLength={4} pattern="\d{4}" value={last4} onChange={(e) => setLast4(e.target.value.replace(/\D/g, ""))} />
                    </Field>
                  </div>
                  <button className="btn" disabled={pm.busy || last4.length !== 4 || !label.trim()} onClick={async () => {
                    const r = await pm.run(() => post(`/api/orgs/${orgId}/payment-methods`, { kind, label, last4 }));
                    if (r) { setLabel(""); setLast4(""); void billing.reload(); }
                  }}>{t("add")}</button>
                </>
              )}
            </Card>

            <Card title={t("billingContact")}>
              {save.error && <Notice tone="bad">{save.error}</Notice>}
              {save.ok && <Notice tone="ok">{save.ok}</Notice>}
              <div className="grid two">
                <Field label={t("contactName")}><input type="text" disabled={!canManage} value={form.billing_contact_name} onChange={(e) => setForm({ ...form, billing_contact_name: e.target.value })} /></Field>
                <Field label={t("contactEmail")}><input type="email" disabled={!canManage} value={form.billing_contact_email} onChange={(e) => setForm({ ...form, billing_contact_email: e.target.value })} /></Field>
                <Field label={t("taxId")}><input type="text" disabled={!canManage} value={form.tax_id} onChange={(e) => setForm({ ...form, tax_id: e.target.value })} /></Field>
                <Field label={t("vatCert")} hint={t("vatCertNote")}><input type="text" disabled={!canManage} value={form.vat_certificate_name} onChange={(e) => setForm({ ...form, vat_certificate_name: e.target.value })} /></Field>
              </div>
              <p className="muted small">{t("vat")}: {Math.round(b.vat_rate * 100)}% {b.vat_exempt && "(exempt)"}</p>
              {isStaff && (
                <label className="check">
                  <input type="checkbox" checked={b.vat_exempt} onChange={async (e) => { await save.run(() => patch(`/api/orgs/${orgId}/billing`, { vat_exempt: e.target.checked })); void billing.reload(); }} />
                  VAT exempt
                </label>
              )}
              {canManage && <button className="btn" disabled={save.busy} onClick={async () => { await save.run(() => patch(`/api/orgs/${orgId}/billing`, form), t("saved")); void billing.reload(); }}>{t("save")}</button>}
              <hr />
              <label className="check">
                <input type="checkbox" disabled={!canManage || renew.busy} checked={b.auto_renew} onChange={async (e) => { await renew.run(() => patch(`/api/orgs/${orgId}/billing`, { auto_renew: e.target.checked })); void billing.reload(); }} />
                {t("autoRenew")}
              </label>
              <p className="muted small">The setting is saved. Automatic renewal itself is not switched on yet because payments are not connected.</p>
            </Card>
          </>
        )}
      </Async>

      <Card title={t("invoices")}>
        <Async state={invoices}>
          {(rows) => (
            <DataTable
              rows={rows}
              rowKey={(r) => r.id}
              columns={[
                { header: t("invoiceNumber"), cell: (r) => <strong>{r.number}</strong> },
                { header: t("when"), cell: (r) => fmtDate(r.issued_at) },
                { header: t("total"), cell: (r) => money(r.total, r.currency) },
                { header: t("status"), cell: (r) => <StatusPill status={r.status} label={r.status} /> },
                { header: t("download"), className: "actions", cell: (r) => <a className="btn small secondary" href={`/api/invoices/${r.id}/pdf`}>{t("pdf")}</a> },
              ]}
            />
          )}
        </Async>
      </Card>

      <Card title={t("purchaseOrders")}>
        <Async state={pos}>
          {(rows) => (
            <DataTable
              rows={rows}
              rowKey={(r) => r.id}
              columns={[
                { header: t("poNumber"), cell: (r) => <strong>{r.po_number}</strong> },
                { header: t("budgetCode"), cell: (r) => r.budget_code ?? "—" },
                { header: t("total"), cell: (r) => money(r.amount) },
                { header: t("status"), cell: (r) => <StatusPill status={r.status} label={r.status} /> },
                ...(isStaff ? [{
                  header: t("actions"), className: "actions",
                  cell: (r: any) => r.status === "pending" ? (
                    <div className="row">
                      <button className="btn small" onClick={async () => { if (confirmChange(t("confirmChange"))) { await post(`/api/purchase-orders/${r.id}/approve`); void pos.reload(); void invoices.reload(); } }}>Approve</button>
                      <button className="btn small danger" onClick={async () => { if (confirmChange(t("confirmChange"))) { await post(`/api/purchase-orders/${r.id}/reject`); void pos.reload(); void invoices.reload(); } }}>Reject</button>
                    </div>
                  ) : null,
                }] : []),
              ]}
            />
          )}
        </Async>
      </Card>
    </>
  );
}
