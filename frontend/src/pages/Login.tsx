import { FormEvent, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError, post } from "../api";
import { Field, Notice, useAction } from "../components/ui";
import { LANGS, useI18n } from "../i18n";
import { useSession } from "../session";

export default function Login() {
  const { t, lang, setLang } = useI18n();
  const { signedIn, authMode } = useSession();
  const taal = authMode === "taal";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [forgot, setForgot] = useState(false);
  const a = useAction();

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (forgot) {
      await a.run(() => post("/api/auth/forgot-password", { email }), t("linkSent"));
      return;
    }
    const res = await a.run(() => post("/api/auth/login", taal ? { username: email, password } : { email, password }));
    if (res) signedIn(res.user);
  }

  return (
    <div className="login">
      <div className="row between" style={{ marginBottom: "1rem" }}>
        <h1 style={{ margin: 0 }}>{t("appName")}</h1>
        <select aria-label={t("language")} value={lang} onChange={(e) => setLang(e.target.value as any)} style={{ width: "auto" }}>
          {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
      </div>
      <form className="card" onSubmit={submit}>
        <h2>{forgot ? t("forgot") : t("signIn")}</h2>
        {a.error && <Notice tone="bad">{a.error}</Notice>}
        {a.ok && <Notice tone="ok">{a.ok}</Notice>}
        {taal && !forgot && <p className="muted small">{t("taalSignInHint")}</p>}
        <Field label={taal ? t("taalUsername") : t("email")}>
          <input type={taal ? "text" : "email"} autoComplete="username" autoCapitalize="none" spellCheck={false} required
            value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        {!forgot && (
          <Field label={t("password")}>
            <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
        )}
        <button className="btn" type="submit" disabled={a.busy} style={{ width: "100%" }}>
          {forgot ? t("sendLink") : t("signIn")}
        </button>
        {!taal && (
          <p style={{ marginBottom: 0 }}>
            <button type="button" className="btn small secondary" onClick={() => { setForgot(!forgot); a.clear(); }}>
              {forgot ? t("backToSignIn") : t("forgot")}
            </button>
          </p>
        )}
      </form>
    </div>
  );
}

/** Opened from the invite or reset link: /set-password?token=... */
export function SetPassword() {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [done, setDone] = useState(false);
  const a = useAction();

  async function submit(e: FormEvent) {
    e.preventDefault();
    const r = await a.run(async () => {
      try {
        return await post("/api/auth/accept-invite", { token, password });
      } catch (err) {
        if (err instanceof ApiError && err.status === 400) return post("/api/auth/reset-password", { token, password });
        throw err;
      }
    });
    if (r) setDone(true);
  }

  return (
    <div className="login">
      <h1>{t("setPassword")}</h1>
      <form className="card" onSubmit={submit}>
        {a.error && <Notice tone="bad">{a.error}</Notice>}
        {done ? (
          <>
            <Notice tone="ok">{t("passwordSet")}</Notice>
            <Link className="btn" to="/">{t("signIn")}</Link>
          </>
        ) : (
          <>
            <Field label={t("newPassword")} hint={t("passwordHint")}>
              <input type="password" autoComplete="new-password" minLength={10} required value={password} onChange={(e) => setPassword(e.target.value)} />
            </Field>
            <button className="btn" type="submit" disabled={a.busy || !token} style={{ width: "100%" }}>{t("save")}</button>
          </>
        )}
      </form>
    </div>
  );
}
