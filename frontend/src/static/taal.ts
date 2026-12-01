// Browser-only mode (the GitHub Pages build): there is no hub server, so the page talks to TA'AL's API directly.
// Each person signs in with their OWN TA'AL editor account; their token is kept in sessionStorage (gone when the
// tab closes) and only ever sent to TA'AL. Only counts and times are rendered: worker names, emails and other
// personal fields TA'AL returns are never displayed or stored. Mirrors backend/app/taal/connector.py.

const TIMEOUT_MS = 20_000;
const CACHE_MS = 45_000;
const ACTIVE_DAYS = 14;
const SESSION_KEY = "taal_session";

type Editor = { id: string; name: string; email: string; role: string; site_ids: string[] };
type Session = { token: string; exp: number; editor: Editor };

export class StaticApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** TA'AL's routes sit at the host root; the /api address people are given is only its Swagger page. */
export function taalRoot(configured: string): string {
  const url = configured.trim().replace(/\/+$/, "");
  return url.endsWith("/api") ? url.slice(0, -4) : url;
}

const ROOT = taalRoot(import.meta.env.VITE_TAAL_API ?? "");

const rid = (r: any): string => String(r?.id ?? r?._id ?? "");

function rows(data: any): any[] {
  if (data && !Array.isArray(data) && typeof data === "object") {
    const keys = Object.keys(data);
    if (keys.length && keys.every((k) => /^\d+$/.test(k))) data = keys.sort((a, b) => +a - +b).map((k) => data[k]); // live /task-performance
    else data = data.data ?? data.items ?? data.results ?? [];
  }
  return Array.isArray(data) ? data.filter((r) => r && typeof r === "object") : [];
}

function when(v: any): number | null {
  if (typeof v !== "string" || !v) return null;
  const t = Date.parse(v);
  return Number.isNaN(t) ? null : t;
}

function jwtExp(token: string): number {
  try {
    const p = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(atob(p + "=".repeat((4 - (p.length % 4)) % 4))).exp * 1000;
  } catch {
    return Date.now() + 30 * 60_000;
  }
}

function loadSession(): Session | null {
  try {
    const s = JSON.parse(sessionStorage.getItem(SESSION_KEY) ?? "null") as Session | null;
    if (s && s.exp > Date.now() + 30_000) return s;
  } catch { /* ignore */ }
  sessionStorage.removeItem(SESSION_KEY);
  return null;
}

async function call(method: string, path: string, body?: unknown, token?: string): Promise<Response> {
  if (!ROOT.startsWith("https://")) throw new StaticApiError(503, "TA'AL connection is not configured for this site.");
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  try {
    return await fetch(ROOT + path, {
      method,
      signal: ctrl.signal,
      headers: { Accept: "application/json", ...(body ? { "Content-Type": "application/json" } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new StaticApiError(503, "TA'AL is temporarily unavailable. Try again in a minute.");
  } finally {
    clearTimeout(timer);
  }
}

function hubUser(e: Editor) {
  return { id: e.id, email: e.email, name: e.name, role: e.role === "ADMIN" ? "platform_admin" : "org_admin", org_id: null, org_name: null };
}

async function login(username: string, password: string) {
  if (!username.trim() || !password) throw new StaticApiError(401, "TA'AL username or password is incorrect.");
  const resp = await call("POST", "/editor/login", { name: username.trim(), password });
  if ([400, 401, 403, 404].includes(resp.status)) throw new StaticApiError(401, "TA'AL username or password is incorrect.");
  if (!resp.ok) throw new StaticApiError(503, "TA'AL sign-in is temporarily unavailable. Try again in a minute.");
  const body = await resp.json().catch(() => null);
  const token = body?.token ?? body?.access_token ?? body?.accessToken;
  const u = body?.user;
  if (typeof token !== "string" || !u || !rid(u)) throw new StaticApiError(503, "TA'AL sign-in answered in a way this site does not recognise.");
  const editor: Editor = {
    id: rid(u),
    name: String(u.name || username).slice(0, 200),
    email: String(u.email || "").toLowerCase(),
    role: String(u.role || "").toUpperCase(),
    site_ids: [...new Set((Array.isArray(u.sites) ? u.sites : []).map((x: any) => (typeof x === "object" ? rid(x) : String(x))).filter(Boolean))] as string[],
  };
  sessionStorage.setItem(SESSION_KEY, JSON.stringify({ token, exp: jwtExp(token), editor } satisfies Session));
  cache = null;
  return { user: hubUser(editor) };
}

async function getJson(path: string, s: Session) {
  const resp = await call("GET", path, undefined, s.token);
  if (resp.status === 401 || resp.status === 403) {
    sessionStorage.removeItem(SESSION_KEY);
    setTimeout(() => window.location.reload(), 1500); // back to the sign-in page
    throw new StaticApiError(401, "Your TA'AL session has expired. Please sign in again.");
  }
  if (resp.status === 404) return null;
  if (!resp.ok) throw new StaticApiError(502, "TA'AL data is temporarily unavailable.");
  return resp.json().catch(() => {
    throw new StaticApiError(502, "TA'AL data is temporarily unavailable.");
  });
}

/** Sites, students and task-performance rows -> dashboard accounts (counts and times only). */
export function buildAccounts(sites: any[], students: any[], performance: any[], now = Date.now()) {
  const cutoff = now - ACTIVE_DAYS * 86_400_000;
  const byId = new Map(students.filter(rid).map((s) => [rid(s), s]));
  const members = new Map<string, Map<string, any>>();
  const add = (siteId: string, wid: string, w: any) => {
    if (!siteId || !wid) return;
    if (!members.has(siteId)) members.set(siteId, new Map());
    if (!members.get(siteId)!.has(wid)) members.get(siteId)!.set(wid, w);
  };
  for (const st of students) {
    const refs = [...(st.siteIds ?? []), ...(Array.isArray(st.sites) ? st.sites : []).map((x: any) => (typeof x === "object" ? rid(x) : String(x)))];
    for (const siteId of refs) add(String(siteId), rid(st), st);
  }
  for (const site of sites) {
    for (const emb of Array.isArray(site.students) ? site.students : []) {
      const wid = typeof emb === "object" ? rid(emb) : String(emb);
      add(rid(site), wid, byId.get(wid) ?? { id: wid, lastLoginAt: typeof emb === "object" ? emb.lastLoginAt : null });
    }
  }
  const perfBySite = new Map<string, any[]>();
  for (const p of performance) {
    const k = String(p.siteId ?? "");
    if (!perfBySite.has(k)) perfBySite.set(k, []);
    perfBySite.get(k)!.push(p);
  }

  return sites.filter(rid).map((site) => {
    const sid = rid(site);
    const workers = [...(members.get(sid)?.values() ?? [])];
    const perf = [...(perfBySite.get(sid) ?? [])].sort((a, b) => (when(b.endTime) ?? 0) - (when(a.endTime) ?? 0));
    const seen = new Map<string, number>();
    for (const w of workers) { const t = when(w.lastLoginAt); if (t) seen.set(rid(w), t); }
    for (const p of perf) {
      const t = when(p.endTime), wid = String(p.studentId ?? "");
      if (t && wid && (!seen.has(wid) || t > seen.get(wid)!)) seen.set(wid, t);
    }
    const ids = new Set(workers.map(rid));
    const active = [...seen].filter(([wid, t]) => t >= cutoff && ids.has(wid)).length;
    const last = seen.size ? Math.max(...seen.values()) : null;
    const minutes = perf
      .map((p) => { const a = when(p.startTime), b = when(p.endTime); return a && b ? (b - a) / 60_000 : -1; })
      .filter((m) => m >= 0 && m < 600);
    const metrics: Record<string, number> = { tasks_completed_7d: perf.length };
    if (minutes.length) metrics.avg_session_minutes = Math.round(minutes.reduce((x, y) => x + y, 0) / minutes.length);
    return {
      id: sid,
      name: String(site.nameInEnglish || site.name || "Unnamed site"),
      status: active ? "active" : "inactive",
      plan: null, region: null,
      seats_total: workers.length, seats_active: active,
      last_active_at: last ? new Date(last).toISOString() : null,
      tasks_completed_7d: perf.length,
      metrics,
      recent_activity: perf.slice(0, 10).map((p) => ({ at: String(p.endTime ?? ""), event: "A worker completed a task" })),
    };
  });
}

let cache: { at: number; userId: string; accounts: ReturnType<typeof buildAccounts> } | null = null;

async function accounts(s: Session) {
  if (cache && cache.userId === s.editor.id && Date.now() - cache.at < CACHE_MS) return { list: cache.accounts, cached: true, at: cache.at };
  const [sites, students, perf] = await Promise.all([
    getJson("/sites", s), getJson("/students", s), getJson("/task-performance?dateFilter=lastWeek", s),
  ]);
  let list = buildAccounts(rows(sites), rows(students), rows(perf)); // personal fields are dropped here
  if (s.editor.role !== "ADMIN") list = list.filter((a) => s.editor.site_ids.includes(a.id));
  cache = { at: Date.now(), userId: s.editor.id, accounts: list };
  return { list, cached: false, at: cache.at };
}

const meta = (cached: boolean, at: number) => ({ source: "taal_api", cached, fetched_at: new Date(at).toISOString() });

/** Answers the app's /api/... calls in browser-only mode. */
export async function staticApi(method: string, path: string, body: any): Promise<any> {
  const p = path.split("?")[0];
  if (p === "/api/auth/config") return { mode: "taal" };
  if (p === "/api/auth/login" && method === "POST") return login(body?.username ?? body?.email ?? "", body?.password ?? "");
  if (p === "/api/auth/logout") { sessionStorage.removeItem(SESSION_KEY); cache = null; return { ok: true }; }
  if (p === "/api/auth/forgot-password") throw new StaticApiError(400, "Passwords are managed in TA'AL. Reset yours in the TA'AL editor app.");

  const s = loadSession();
  if (!s) throw new StaticApiError(401, "Not signed in.");
  if (p === "/api/auth/me") return hubUser(s.editor);
  if (p === "/api/orgs") return [];
  if (p === "/api/taal/accounts") {
    const { list, cached, at } = await accounts(s);
    return { ...meta(cached, at), accounts: list.map(({ metrics, recent_activity, ...summary }) => summary) };
  }
  const m = p.match(/^\/api\/taal\/accounts\/(.+)$/);
  if (m) {
    const { list, cached, at } = await accounts(s);
    const account = list.find((a) => a.id === decodeURIComponent(m[1]));
    if (!account) throw new StaticApiError(404, "Not found.");
    return { ...meta(cached, at), account };
  }
  throw new StaticApiError(404, "Not available in this version.");
}
