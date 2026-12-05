import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError, setUnauthorizedHandler, tokenStore } from "./api";
import { useGet } from "./hooks";
import type { Branch, Org, Role, User } from "./types";

interface AuthCtx {
  token: string | null; user?: User; org?: Org; role?: Role; loading: boolean; hasOrg: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (full_name: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  isManager: boolean; isOwner: boolean;
  branches: Branch[]; branchId: string; setBranchId: (id: string) => void; branchName: (id: string) => string;
}
const Ctx = createContext<AuthCtx | null>(null);
const BRANCH_KEY = "pharmastock.branch";

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [token, setToken] = useState<string | null>(tokenStore.get());
  const [branchId, setBranch] = useState<string>(localStorage.getItem(BRANCH_KEY) ?? "");

  const clearSession = useCallback(() => {
    tokenStore.clear();
    setToken(null);
    qc.clear();
  }, [qc]);
  useEffect(() => setUnauthorizedHandler(clearSession), [clearSession]);

  const me = useGet<User>("/auth/me", undefined, { enabled: !!token });
  const org = useGet<Org>("/organizations/current", undefined, { enabled: !!token && me.isSuccess });
  const branchesQ = useGet<Branch[]>("/branches", undefined, { enabled: !!org.data });
  const branches = branchesQ.data ?? [];

  // A saved branch that is no longer accessible falls back to "all".
  useEffect(() => {
    if (branchId && branchesQ.data && !branchesQ.data.some((b) => b.id === branchId)) {
      setBranch("");
      localStorage.removeItem(BRANCH_KEY);
    }
  }, [branchId, branchesQ.data]);

  const setBranchId = useCallback((id: string) => {
    setBranch(id);
    id ? localStorage.setItem(BRANCH_KEY, id) : localStorage.removeItem(BRANCH_KEY);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const r = await api.post<{ access_token: string }>("/auth/login", { email, password });
    qc.clear();
    tokenStore.set(r.access_token);
    setToken(r.access_token);
  }, [qc]);

  const register = useCallback(async (full_name: string, email: string, password: string) => {
    await api.post("/auth/register", { full_name, email, password });
    await login(email, password);
  }, [login]);

  const logout = useCallback(async () => {
    try { await api.post("/auth/logout"); } catch { /* token may already be invalid */ }
    clearSession();
  }, [clearSession]);

  const hasOrg = !!org.data;
  const noOrgYet = org.error instanceof ApiError && org.error.status === 403;
  const value = useMemo<AuthCtx>(() => ({
    token, user: me.data, org: org.data, role: org.data?.role, hasOrg,
    loading: !!token && (me.isLoading || (me.isSuccess && org.isLoading && !noOrgYet)),
    login, register, logout, isOwner: org.data?.role === "owner", isManager: org.data?.role === "owner" || org.data?.role === "manager",
    branches, branchId, setBranchId, branchName: (id) => branches.find((b) => b.id === id)?.name ?? "—",
  }), [token, me.data, me.isLoading, me.isSuccess, org.data, org.isLoading, noOrgYet, hasOrg, login, register, logout, branches, branchId, setBranchId]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useAuth = () => {
  const c = useContext(Ctx);
  if (!c) throw new Error("AuthProvider missing");
  return c;
};
export const useCurrency = () => useAuth().org?.currency ?? "BDT";
