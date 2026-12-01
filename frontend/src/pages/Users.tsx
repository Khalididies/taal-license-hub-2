import { useState } from "react";
import { get, patch, post } from "../api";
import { Async, Card, confirmChange, DataTable, Field, Notice, useAction, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId, useSession } from "../session";

/** Org admins add people. New users get an invite link to set their own password. */
export default function Users() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const { user, authMode } = useSession();
  const state = useAsync(() => get<any[]>(`/api/orgs/${orgId}/users`), [orgId]);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState("job_coach");
  const a = useAction();

  return (
    <>
      <h1>{t("users")}</h1>
      <Card title={t("addUser")}>
        {a.error && <Notice tone="bad">{a.error}</Notice>}
        {a.ok && <Notice tone="ok">{a.ok}</Notice>}
        <div className="grid two">
          <Field label={t("name")}><input type="text" value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label={t("email")}><input type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <Field label={t("role")}>
            <select value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="job_coach">{t("roleJob_coach")}</option>
              <option value="org_admin">{t("roleOrg_admin")}</option>
            </select>
          </Field>
        </div>
        <p className="muted small">{t(authMode === "taal" ? "inviteNoteTaal" : "inviteNote")}</p>
        <button className="btn" disabled={a.busy || !email.trim() || !name.trim()} onClick={async () => {
          const r = await a.run(() => post(`/api/orgs/${orgId}/users`, { email, name, role }), t(authMode === "taal" ? "userAdded" : "invitePending"));
          if (r) { setEmail(""); setName(""); void state.reload(); }
        }}>{t("add")}</button>
      </Card>

      <Card>
        <Async state={state}>
          {(rows) => (
            <DataTable
              rows={rows}
              rowKey={(r) => r.id}
              columns={[
                { header: t("name"), cell: (r) => <strong>{r.name}</strong> },
                { header: t("email"), cell: (r) => r.email },
                { header: t("role"), cell: (r) => t("role" + r.role.charAt(0).toUpperCase() + r.role.slice(1)) },
                { header: t("status"), cell: (r) => r.invite_pending ? <span className="pill warn">{t(authMode === "taal" ? "notSignedInYet" : "invitePending")}</span> : <span className={`pill ${r.active ? "ok" : "bad"}`}>{r.active ? t("statusActive") : "—"}</span> },
                {
                  header: t("actions"), className: "actions",
                  cell: (r) => (
                    <div className="row">
                      {r.invite_pending && authMode !== "taal" && <button className="btn small secondary" onClick={async () => { await a.run(() => post(`/api/users/${r.id}/resend-invite`), t("invitePending")); }}>{t("resendInvite")}</button>}
                      {r.id !== user?.id && (
                        <button className="btn small secondary" onClick={async () => {
                          if (!confirmChange(t("confirmChange"))) return;
                          await a.run(() => patch(`/api/users/${r.id}`, { active: !r.active }));
                          void state.reload();
                        }}>{r.active ? t("deactivate") : t("activate")}</button>
                      )}
                    </div>
                  ),
                },
              ]}
            />
          )}
        </Async>
      </Card>
    </>
  );
}
