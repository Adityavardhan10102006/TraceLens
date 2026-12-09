"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  Bell,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  FolderKanban,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  ScrollText,
  Settings,
  X,
} from "lucide-react";
import { TimeRangeOption, useApp } from "@/components/providers/AppProvider";
import { LoadingState } from "@/components/ui/primitives";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/projects", label: "Projects", icon: FolderKanban },
  { href: "/logs", label: "Logs", icon: ScrollText },
  { href: "/traces", label: "Traces", icon: GitBranch },
  { href: "/metrics", label: "Metrics", icon: Activity },
  { href: "/alerts", label: "Alerts", icon: Bell },
  { href: "/incidents", label: "Incidents", icon: AlertTriangle },
  { href: "/runbooks", label: "Runbooks", icon: BookOpen },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const {
    user,
    authLoading,
    workspaces,
    activeWorkspace,
    projects,
    activeProject,
    timeRange,
    setTimeRange,
    selectWorkspace,
    selectProject,
    logout,
  } = useApp();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/login");
    }
  }, [authLoading, user, router]);

  if (authLoading || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center p-6 bg-background">
        <div className="w-full max-w-sm">
          <LoadingState label="Verifying authenticated session..." />
        </div>
      </div>
    );
  }

  const segments = pathname.split("/").filter(Boolean);

  return (
    <div className="min-h-screen flex bg-background text-text-primary">
      {/* Mobile Drawer Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        aria-label="Primary Navigation"
        className={`fixed inset-y-0 left-0 z-50 lg:static flex flex-col border-r border-border bg-surface transition-all duration-200 ${
          collapsed ? "w-16" : "w-60"
        } ${mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        {/* Brand */}
        <div className="h-14 px-3.5 border-b border-border flex items-center justify-between">
          <Link href="/dashboard" className="flex items-center gap-2.5 overflow-hidden">
            <div className="w-7 h-7 rounded bg-accent flex items-center justify-center font-mono font-bold text-white text-sm shrink-0">
              TL
            </div>
            {!collapsed && (
              <span className="font-bold text-sm tracking-tight text-text-primary truncate">
                TraceLens
              </span>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden lg:inline-flex p-1 rounded text-text-muted hover:text-text-primary hover:bg-surface-raised"
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
            className="lg:hidden p-1 rounded text-text-muted hover:text-text-primary"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Workspace & Project Switchers */}
        {!collapsed && (
          <div className="p-3 border-b border-border space-y-2.5">
            <div>
              <label
                htmlFor="sidebar-workspace-select"
                className="block text-[10px] font-mono uppercase text-text-muted mb-1"
              >
                Workspace
              </label>
              <select
                id="sidebar-workspace-select"
                value={activeWorkspace?.id || ""}
                onChange={(e) => {
                  const ws = workspaces.find((w) => w.id === e.target.value);
                  if (ws) selectWorkspace(ws);
                }}
                className="w-full px-2 py-1.5 text-xs bg-background border border-border rounded text-text-primary focus:outline-none focus:border-accent"
              >
                {workspaces.length === 0 ? (
                  <option value="">No workspaces</option>
                ) : (
                  workspaces.map((ws) => (
                    <option key={ws.id} value={ws.id}>
                      {ws.name} ({ws.current_user_role})
                    </option>
                  ))
                )}
              </select>
            </div>

            <div>
              <label
                htmlFor="sidebar-project-select"
                className="block text-[10px] font-mono uppercase text-text-muted mb-1"
              >
                Project
              </label>
              <select
                id="sidebar-project-select"
                value={activeProject?.id || ""}
                onChange={(e) => {
                  const p = projects.find((pr) => pr.id === e.target.value);
                  if (p) selectProject(p);
                }}
                className="w-full px-2 py-1.5 text-xs bg-background border border-border rounded text-text-primary focus:outline-none focus:border-accent"
              >
                {projects.length === 0 ? (
                  <option value="">No projects</option>
                ) : (
                  projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))
                )}
              </select>
            </div>
          </div>
        )}

        {/* Navigation Links */}
        <nav className="flex-1 p-2 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                title={collapsed ? item.label : undefined}
                className={`flex items-center gap-3 px-2.5 py-2 rounded-md text-xs font-medium transition ${
                  active
                    ? "bg-accent/15 text-accent border border-accent/30"
                    : "text-text-secondary hover:text-text-primary hover:bg-surface-raised border border-transparent"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </Link>
            );
          })}
        </nav>

        {/* User Footer */}
        <div className="p-3 border-t border-border flex items-center justify-between gap-2">
          {!collapsed && (
            <div className="min-w-0">
              <p className="text-xs font-medium text-text-primary truncate">
                {user.full_name || user.email}
              </p>
              <p className="text-[10px] font-mono text-text-muted truncate">{user.email}</p>
            </div>
          )}
          <button
            type="button"
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
            aria-label="Sign out"
            title="Sign out"
            className="p-1.5 rounded text-text-muted hover:text-danger hover:bg-surface-raised shrink-0"
          >
            <LogOut className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
      </aside>

      {/* Main Content Wrapper */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Topbar */}
        <header className="h-14 px-4 sm:px-6 border-b border-border bg-surface/60 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden p-1.5 rounded text-text-secondary hover:text-text-primary hover:bg-surface-raised"
            >
              <Menu className="w-5 h-5" />
            </button>

            {/* Breadcrumbs */}
            <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs font-mono">
              <Link href="/dashboard" className="text-text-muted hover:text-text-primary">
                {activeWorkspace?.slug || "tracelens"}
              </Link>
              {segments.map((seg, idx) => (
                <React.Fragment key={idx}>
                  <span className="text-text-muted">/</span>
                  <span
                    className={
                      idx === segments.length - 1
                        ? "text-text-primary font-semibold truncate max-w-[180px]"
                        : "text-text-muted"
                    }
                  >
                    {seg}
                  </span>
                </React.Fragment>
              ))}
            </nav>
          </div>

          {/* Global Time-Range Selector */}
          <div className="flex items-center gap-2">
            <label htmlFor="global-time-range" className="sr-only">
              Global time range
            </label>
            <select
              id="global-time-range"
              value={timeRange}
              onChange={(e) => setTimeRange(e.target.value as TimeRangeOption)}
              className="px-2.5 py-1 text-xs font-mono bg-background border border-border rounded text-text-secondary focus:outline-none focus:border-accent"
            >
              <option value="15m">Last 15m</option>
              <option value="1h">Last 1h</option>
              <option value="6h">Last 6h</option>
              <option value="24h">Last 24h</option>
            </select>
          </div>
        </header>

        {/* Page Content */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto space-y-6">
          {children}
        </main>
      </div>
    </div>
  );
}
