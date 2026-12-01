import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { get } from "../api";
import { LANGS, useI18n } from "../i18n";
import { useSession } from "../session";
import { Loading, useAsync } from "./ui";

const NAV: { to: string; key: string; end?: boolean; managerOnly?: boolean }[] = [
  { to: "/", key: "navPortfolio", end: true },
  { to: "/accounts", key: "navAccounts" },
  { to: "/purchase", key: "navPurchase" },
  { to: "/seats", key: "navSeats" },
  { to: "/utilization", key: "navUtilization" },
  { to: "/billing", key: "navBilling" },
  { to: "/renewal", key: "navRenewal" },
  { to: "/audit", key: "navAudit" },
  { to: "/alerts", key: "navAlerts" },
  { to: "/users", key: "navUsers", managerOnly: true },
];

export default function Layout() {
  const { t, lang, setLang } = useI18n();
  const { user, orgs, orgId, setOrgId, search, setSearch, signOut, canManage } = useSession();
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const items = NAV.filter((n) => !n.managerOnly || canManage);

  const unread = useAsync(
    async () => (orgId ? (await get<any[]>(`/api/orgs/${orgId}/notifications`)).filter((n) => !n.read).length : 0),
    [orgId, location.pathname],
  );

  const links = (onClick?: () => void) =>
    items.map((n) => (
      <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => "navlink" + (isActive ? " active" : "")} onClick={onClick}>
        {t(n.key)}
      </NavLink>
    ));

  return (
    <>
      <header className="topbar">
        <button className="iconbtn menubtn" aria-label={t("menu")} onClick={() => setOpen(true)}>☰</button>
        <span className="brand">{t("appName")}</span>
        {orgs.length > 1 && (
          <select aria-label={t("organization")} value={orgId ?? ""} onChange={(e) => setOrgId(Number(e.target.value))} style={{ maxWidth: "11rem" }}>
            {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        )}
        <select aria-label={t("language")} value={lang} onChange={(e) => setLang(e.target.value as any)}>
          {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
        <NavLink to="/alerts" className="iconbtn" aria-label={t("alerts")} style={{ display: "grid", placeItems: "center", color: "#fff", textDecoration: "none" }}>
          🔔{!!unread.data && <span className="badge-dot">{unread.data}</span>}
        </NavLink>
        <button className="iconbtn" onClick={() => void signOut()}>{t("signOut")}</button>
      </header>
      <div className="searchbar">
        <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t("search")} aria-label={t("search")} />
      </div>

      <div className="shell">
        <nav className="sidebar" aria-label="Main">{links()}</nav>
        <main className="main">
          {orgId ? <Outlet /> : user ? <p className="muted">No organization is available for this account.</p> : <Loading />}
        </main>
      </div>

      <nav className="tabbar" aria-label="Quick">
        <NavLink to="/" end className={({ isActive }) => (isActive ? "active" : "")}>{t("navPortfolio")}</NavLink>
        <NavLink to="/accounts" className={({ isActive }) => (isActive ? "active" : "")}>{t("navAccounts")}</NavLink>
        <NavLink to="/seats" className={({ isActive }) => (isActive ? "active" : "")}>{t("navSeats")}</NavLink>
        <button onClick={() => setOpen(true)}>{t("menu")}</button>
      </nav>

      {open && (
        <div className="drawer" role="dialog" aria-modal="true" aria-label={t("menu")}>
          <div className="scrim" onClick={() => setOpen(false)} />
          <nav>
            <div className="row between" style={{ marginBottom: ".5rem" }}>
              <strong>{user?.name}</strong>
              <button className="btn small secondary" onClick={() => setOpen(false)}>{t("close")}</button>
            </div>
            {links(() => setOpen(false))}
          </nav>
        </div>
      )}
    </>
  );
}
