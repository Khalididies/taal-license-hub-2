import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { ApiError, get, post } from "./api";

export type User = { id: number; email: string; name: string; role: string; org_id: number | null; org_name: string | null };
export type Org = { id: number; name: string; country: string };

type Ctx = {
  user: User | null;
  ready: boolean;
  orgs: Org[];
  orgId: number | null;
  setOrgId: (id: number) => void;
  search: string;
  setSearch: (s: string) => void;
  signedIn: (u: User) => void;
  signOut: () => Promise<void>;
  canManage: boolean;
  isStaff: boolean;
  /** "taal": people sign in with TA'AL editor accounts; "local": hub passwords. */
  authMode: "taal" | "local";
};

const SessionContext = createContext<Ctx>(null as unknown as Ctx);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [orgs, setOrgs] = useState<Org[]>([]);
  const [orgId, setOrgIdState] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [authMode, setAuthMode] = useState<"taal" | "local">("taal");

  const loadOrgs = useCallback(async (u: User) => {
    const list = await get<Org[]>("/api/orgs");
    setOrgs(list);
    let saved: number | null = null;
    try { saved = Number(localStorage.getItem("orgId")) || null; } catch { /* ignore */ }
    const pick = list.find((o) => o.id === saved)?.id ?? u.org_id ?? list[0]?.id ?? null;
    setOrgIdState(pick);
  }, []);

  // A page refresh keeps you signed in: the HttpOnly cookie is checked with /auth/me.
  useEffect(() => {
    (async () => {
      try {
        const cfg = await get<{ mode: "taal" | "local" }>("/api/auth/config");
        setAuthMode(cfg.mode);
      } catch { /* keep the default */ }
      try {
        const u = await get<User>("/api/auth/me");
        setUser(u);
        await loadOrgs(u);
      } catch (e) {
        if (!(e instanceof ApiError)) console.error(e);
      } finally {
        setReady(true);
      }
    })();
  }, [loadOrgs]);

  const value: Ctx = {
    user, ready, orgs, orgId, search, setSearch,
    setOrgId: (id) => {
      setOrgIdState(id);
      try { localStorage.setItem("orgId", String(id)); } catch { /* ignore */ }
    },
    signedIn: (u) => { setUser(u); void loadOrgs(u); },
    signOut: async () => {
      try { await post("/api/auth/logout"); } catch { /* still sign out locally */ }
      setUser(null); setOrgs([]); setOrgIdState(null);
    },
    canManage: user?.role === "platform_admin" || user?.role === "org_admin",
    isStaff: user?.role === "platform_admin",
    authMode,
  };
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export const useSession = () => useContext(SessionContext);

/** For pages that only render once an organization is selected. */
export function useOrgId(): number {
  return useContext(SessionContext).orgId as number;
}
