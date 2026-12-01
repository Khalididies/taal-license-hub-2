import { useEffect, useState } from "react";
import { get, post } from "../api";
import { Async, Card, Field, fmtDate, Notice, useAction, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId, useSession } from "../session";
import { CostLines, useQuote } from "./Purchase";

/** Screen 6: renew or expand a license. Renewal adds time on top of the current term. */
export default function Renewal() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const { canManage } = useSession();
  const list = useAsync(() => get(`/api/orgs/${orgId}/portfolio`), [orgId]);
  const [licenseId, setLicenseId] = useState<number | null>(null);
  const [term, setTerm] = useState(1);
  const [seats, setSeats] = useState<number | null>(null);
  const [sig, setSig] = useState("");
  const [po, setPo] = useState("");
  const [done, setDone] = useState<any>(null);
  const a = useAction();

  const licenses: any[] = (list.data?.licenses ?? []).filter((l: any) => l.status !== "pending_po");
  useEffect(() => {
    if (licenseId == null && licenses.length) setLicenseId(licenses[0].id);
  }, [licenses.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const current = licenses.find((l) => l.id === licenseId);
  useEffect(() => { if (current) setSeats(current.seats); }, [licenseId]); // eslint-disable-line react-hooks/exhaustive-deps

  const { quote, error } = useQuote(`/api/licenses/${licenseId}/renewal-quote?term_years=${term}&seats=${seats}`, !!current && seats != null && seats >= 1);

  async function renew() {
    const r = await a.run(() => post(`/api/licenses/${licenseId}/renew`, { term_years: term, seats, signature_name: sig, po_number: po || null }));
    if (r) { setDone(r); void list.reload(); }
  }

  return (
    <>
      <h1>{t("renewal")}</h1>
      <Async state={list}>
        {() => (
          <>
            {done && <Notice tone="ok">{t("renewed", { d: fmtDate(done.expiry_date) })} · {done.invoice_number}</Notice>}
            <Card>
              <Field label={t("pickContract")}>
                <select value={licenseId ?? ""} onChange={(e) => { setLicenseId(Number(e.target.value)); setDone(null); }}>
                  {licenses.map((l) => <option key={l.id} value={l.id}>{l.contract_key} · {l.department ?? ""} · {fmtDate(l.expiry_date)}</option>)}
                </select>
              </Field>
              {quote && (
                <Notice tone={quote.days_remaining < 0 ? "bad" : quote.days_remaining <= 60 ? "" : "info"}>
                  {quote.days_remaining >= 0 ? t("daysRemaining", { n: quote.days_remaining }) : t("statusExpired")} · {t("multiYear")}
                </Notice>
              )}
              <Field label={t("term")}>
                <select value={term} onChange={(e) => setTerm(Number(e.target.value))}>
                  <option value={1}>1 {t("year")}</option>
                  <option value={2}>2 {t("years")} (-5%)</option>
                  <option value={3}>3 {t("years")} (-10%)</option>
                </select>
              </Field>
              {current && seats != null && (
                <Field label={`${t("seatExpansion")}: ${seats}`} hint={t("minSeats", { n: current.seats_used })}>
                  <input type="range" min={Math.max(1, current.seats_used)} max={Math.max(300, current.seats + 100)} value={seats} onChange={(e) => setSeats(Number(e.target.value))} />
                </Field>
              )}
              <Field label={t("poNumber")}><input type="text" value={po} onChange={(e) => setPo(e.target.value)} /></Field>
              <Field label={t("signature")}><input type="text" autoComplete="name" value={sig} onChange={(e) => setSig(e.target.value)} /></Field>
            </Card>
            <Card title={t("total")}>
              {error && <Notice tone="bad">{error}</Notice>}
              {quote && <CostLines q={quote} />}
            </Card>
            {a.error && <Notice tone="bad">{a.error}</Notice>}
            <button className="btn" style={{ width: "100%" }} disabled={a.busy || !canManage || !quote || !sig.trim()} onClick={renew}>{t("renewNow")}</button>
          </>
        )}
      </Async>
    </>
  );
}
