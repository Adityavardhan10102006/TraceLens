"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiClientError, User, Workspace } from "@/lib/api";

export interface ProjectSummary {
  id: string;
  name: string;
  slug: string;
  description: string;
}

export type TimeRangeOption = "15m" | "1h" | "6h" | "24h";

interface AppContextValue {
  user: User | null;
  authLoading: boolean;
  workspaces: Workspace[];
  activeWorkspace: Workspace | null;
  projects: ProjectSummary[];
  activeProject: ProjectSummary | null;
  timeRange: TimeRangeOption;
  canEdit: boolean;
  canAdmin: boolean;
  setTimeRange: (range: TimeRangeOption) => void;
  selectWorkspace: (ws: Workspace) => Promise<void>;
  selectProject: (proj: ProjectSummary) => void;
  refreshWorkspaces: () => Promise<void>;
  refreshProjects: (workspaceId: string) => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => Promise<void>;
  getTimeWindowIso: () => { start_time: string; end_time: string };
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspace, setActiveWorkspace] = useState<Workspace | null>(null);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [activeProject, setActiveProject] = useState<ProjectSummary | null>(null);
  const [timeRange, setTimeRange] = useState<TimeRangeOption>("1h");

  const refreshProjects = useCallback(async (workspaceId: string) => {
    try {
      const pRes = await api.listWorkspaceProjects(workspaceId);
      const list = pRes.data || [];
      setProjects(list);
      setActiveProject((prev) => {
        if (prev && list.some((p) => p.id === prev.id)) return prev;
        return list.length > 0 ? list[0] : null;
      });
    } catch {
      setProjects([]);
      setActiveProject(null);
    }
  }, []);

  const selectWorkspace = useCallback(
    async (ws: Workspace) => {
      setActiveWorkspace(ws);
      setActiveProject(null);
      await refreshProjects(ws.id);
    },
    [refreshProjects]
  );

  const refreshWorkspaces = useCallback(async () => {
    try {
      const res = await api.listWorkspaces();
      const list = res.data || [];
      setWorkspaces(list);
      if (list.length > 0) {
        const target =
          activeWorkspace && list.find((w) => w.id === activeWorkspace.id)
            ? list.find((w) => w.id === activeWorkspace.id)!
            : list[0];
        await selectWorkspace(target);
      } else {
        setActiveWorkspace(null);
        setProjects([]);
        setActiveProject(null);
      }
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        setUser(null);
      }
    }
  }, [activeWorkspace, selectWorkspace]);

  const restoreSession = useCallback(async () => {
    try {
      setAuthLoading(true);
      const res = await api.getMe();
      if (res.data?.user) {
        setUser(res.data.user);
        const wsRes = await api.listWorkspaces();
        const wsList = wsRes.data || [];
        setWorkspaces(wsList);
        if (wsList.length > 0) {
          setActiveWorkspace(wsList[0]);
          await refreshProjects(wsList[0].id);
        }
      }
    } catch {
      setUser(null);
      setWorkspaces([]);
      setActiveWorkspace(null);
    } finally {
      setAuthLoading(false);
    }
  }, [refreshProjects]);

  useEffect(() => {
    restoreSession();
  }, [restoreSession]);

  const login = async (email: string, password: string) => {
    const res = await api.login({ email, password });
    setUser(res.data.user);
    const wsRes = await api.listWorkspaces();
    const wsList = wsRes.data || [];
    setWorkspaces(wsList);
    if (wsList.length > 0) {
      await selectWorkspace(wsList[0]);
    }
  };

  const register = async (email: string, password: string, fullName: string) => {
    const res = await api.register({ email, password, full_name: fullName });
    setUser(res.data.user);
    const wsRes = await api.listWorkspaces();
    const wsList = wsRes.data || [];
    setWorkspaces(wsList);
    if (wsList.length > 0) {
      await selectWorkspace(wsList[0]);
    }
  };

  const logout = async () => {
    try {
      await api.logout();
    } finally {
      setUser(null);
      setWorkspaces([]);
      setActiveWorkspace(null);
      setProjects([]);
      setActiveProject(null);
    }
  };

  const getTimeWindowIso = useCallback(() => {
    const end = new Date();
    const minutesMap: Record<TimeRangeOption, number> = {
      "15m": 15,
      "1h": 60,
      "6h": 360,
      "24h": 1440,
    };
    const start = new Date(end.getTime() - minutesMap[timeRange] * 60_000);
    return { start_time: start.toISOString(), end_time: end.toISOString() };
  }, [timeRange]);

  const role = activeWorkspace?.current_user_role || "";
  const canEdit = ["owner", "admin", "engineer"].includes(role);
  const canAdmin = ["owner", "admin"].includes(role);

  return (
    <AppContext.Provider
      value={{
        user,
        authLoading,
        workspaces,
        activeWorkspace,
        projects,
        activeProject,
        timeRange,
        canEdit,
        canAdmin,
        setTimeRange,
        selectWorkspace,
        selectProject: setActiveProject,
        refreshWorkspaces,
        refreshProjects,
        login,
        register,
        logout,
        getTimeWindowIso,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useApp must be used inside AppProvider");
  }
  return ctx;
}
