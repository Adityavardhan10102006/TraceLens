"use client";

import { useEffect, useState } from "react";
import {
  api,
  LogRecord,
  MetricSeries,
  TraceDetail,
  TraceSummary,
  User,
  Workspace,
  WorkspaceMember,
} from "@/lib/api";

export default function HomePage() {
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspace, setActiveWorkspace] = useState<Workspace | null>(null);
  const [projects, setProjects] = useState<Array<{ id: string; name: string; slug: string }>>([]);
  const [activeProject, setActiveProject] = useState<{ id: string; name: string; slug: string } | null>(null);
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [activeTab, setActiveTab] = useState<"explorer" | "settings">("explorer");
  const [telemetryTab, setTelemetryTab] = useState<"logs" | "traces" | "metrics">("logs");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Form states
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");

  // Telemetry state
  const [logs, setLogs] = useState<LogRecord[]>([]);
  const [logFilterSeverity, setLogFilterSeverity] = useState("");
  const [logSearch, setLogSearch] = useState("");
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [selectedTrace, setSelectedTrace] = useState<TraceDetail | null>(null);
  const [metrics, setMetrics] = useState<MetricSeries[]>([]);
  const [metricQueryName, setMetricQueryName] = useState("http_requests_total");
  const [telemetryLoading, setTelemetryLoading] = useState(false);

  // Workspace creation form
  const [newWsName, setNewWsName] = useState("");
  const [newProjName, setNewProjName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("engineer");

  useEffect(() => {
    restoreSession();
  }, []);

  async function restoreSession() {
    try {
      setLoading(true);
      const res = await api.getMe();
      if (res.data?.user) {
        setCurrentUser(res.data.user);
        await loadWorkspaces();
      }
    } catch {
      setCurrentUser(null);
    } finally {
      setLoading(false);
    }
  }

  async function loadWorkspaces() {
    try {
      const res = await api.listWorkspaces();
      const list = res.data || [];
      setWorkspaces(list);
      if (list.length > 0 && !activeWorkspace) {
        selectWorkspace(list[0]);
      }
    } catch (err: unknown) {
      if (err instanceof Error) setErrorMessage(err.message);
    }
  }

  async function selectWorkspace(ws: Workspace) {
    setActiveWorkspace(ws);
    try {
      const [mRes, pRes] = await Promise.all([
        api.listWorkspaceMembers(ws.id),
        api.listWorkspaceProjects(ws.id),
      ]);
      setMembers(mRes.data || []);
      const projs = pRes.data || [];
      setProjects(projs);
      if (projs.length > 0) {
        selectProject(projs[0]);
      } else {
        setActiveProject(null);
        setLogs([]);
        setTraces([]);
        setMetrics([]);
      }
    } catch {
      setMembers([]);
      setProjects([]);
    }
  }

  async function selectProject(proj: { id: string; name: string; slug: string }) {
    setActiveProject(proj);
    setSelectedTrace(null);
    loadTelemetry(proj.id, telemetryTab);
  }

  async function loadTelemetry(projectId: string, tab: "logs" | "traces" | "metrics") {
    setTelemetryLoading(true);
    setErrorMessage(null);
    try {
      if (tab === "logs") {
        const params: Record<string, string> = {};
        if (logFilterSeverity) params.severity = logFilterSeverity;
        if (logSearch) params.search = logSearch;
        const res = await api.getLogs(projectId, params);
        setLogs(res.data?.items || []);
      } else if (tab === "traces") {
        const res = await api.getTraces(projectId);
        setTraces(res.data?.items || []);
      } else if (tab === "metrics") {
        const res = await api.getMetrics(projectId, { metric_name: metricQueryName });
        setMetrics(res.data?.series || []);
      }
    } catch (err: unknown) {
      if (err instanceof Error) setErrorMessage(err.message);
    } finally {
      setTelemetryLoading(false);
    }
  }

  async function viewTraceDetail(traceId: string) {
    if (!activeProject) return;
    setTelemetryLoading(true);
    try {
      const res = await api.getTraceDetail(activeProject.id, traceId);
      setSelectedTrace(res.data || null);
    } catch (err: unknown) {
      if (err instanceof Error) setErrorMessage(err.message);
    } finally {
      setTelemetryLoading(false);
    }
  }

  async function handleAuthSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErrorMessage(null);
    try {
      if (authMode === "register") {
        const res = await api.register({ email, password, full_name: fullName });
        setCurrentUser(res.data.user);
      } else {
        const res = await api.login({ email, password });
        setCurrentUser(res.data.user);
      }
      setEmail("");
      setPassword("");
      setFullName("");
      await loadWorkspaces();
    } catch (err: unknown) {
      if (err instanceof Error) setErrorMessage(err.message);
      else setErrorMessage("Authentication failed");
    }
  }

  async function handleLogout() {
    try {
      await api.logout();
    } finally {
      setCurrentUser(null);
      setWorkspaces([]);
      setActiveWorkspace(null);
      setMembers([]);
      setProjects([]);
      setActiveProject(null);
    }
  }

  async function handleCreateWorkspace(e: React.FormEvent) {
    e.preventDefault();
    if (!newWsName.trim()) return;
    try {
      const res = await api.createWorkspace({ name: newWsName });
      setNewWsName("");
      await loadWorkspaces();
      selectWorkspace(res.data);
    } catch (err: unknown) {
      if (err instanceof Error) setErrorMessage(err.message);
    }
  }

  async function handleCreateProject(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !newProjName.trim()) return;
    try {
      const res = await api.createWorkspaceProject(activeWorkspace.id, { name: newProjName });
      setNewProjName("");
      const pRes = await api.listWorkspaceProjects(activeWorkspace.id);
      setProjects(pRes.data || []);
      selectProject(res.data);
    } catch (err: unknown) {
      if (err instanceof Error) setErrorMessage(err.message);
    }
  }

  return (
    <div className="flex-1 flex flex-col p-6 sm:p-10 max-w-7xl mx-auto w-full">
      {/* Header */}
      <header className="border-b border-border pb-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded bg-accent flex items-center justify-center font-mono font-bold text-white text-lg">
              TL
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-text-primary">
              TraceLens
            </h1>
          </div>
          <p className="text-sm text-text-secondary mt-1">
            Self-hosted observability with AI-assisted incident investigation
          </p>
        </div>

        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2 font-mono text-xs px-3 py-1.5 rounded border border-border bg-surface">
            <span className="text-text-muted">Phase:</span>
            <span className="text-accent font-semibold">04 Query Engine</span>
          </div>
          {currentUser && (
            <button
              onClick={handleLogout}
              className="text-xs px-3 py-1.5 rounded border border-border hover:bg-surface text-danger transition"
            >
              Sign out
            </button>
          )}
        </div>
      </header>

      {/* Messages */}
      {errorMessage && (
        <div className="mt-4 p-3 bg-danger/10 border border-danger/30 rounded text-xs text-danger">
          {errorMessage}
        </div>
      )}

      {/* Main Content Area */}
      <main className="my-6 flex-1">
        {loading ? (
          <div className="py-20 text-center font-mono text-sm text-text-muted animate-pulse">
            Loading session...
          </div>
        ) : !currentUser ? (
          /* Sign In / Registration Form */
          <div className="max-w-md mx-auto rounded-lg border border-border bg-surface p-8 shadow-sm">
            <div className="flex border-b border-border mb-6">
              <button
                type="button"
                onClick={() => setAuthMode("login")}
                className={`flex-1 pb-3 text-sm font-medium border-b-2 transition ${
                  authMode === "login"
                    ? "border-accent text-accent font-semibold"
                    : "border-transparent text-text-muted hover:text-text-primary"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => setAuthMode("register")}
                className={`flex-1 pb-3 text-sm font-medium border-b-2 transition ${
                  authMode === "register"
                    ? "border-accent text-accent font-semibold"
                    : "border-transparent text-text-muted hover:text-text-primary"
                }`}
              >
                Create Account
              </button>
            </div>

            <form onSubmit={handleAuthSubmit} className="space-y-4">
              {authMode === "register" && (
                <div>
                  <label className="block text-xs font-medium text-text-secondary mb-1">Full Name</label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Ada Lovelace"
                    className="w-full px-3 py-2 text-sm bg-bg border border-border rounded text-text-primary focus:outline-none focus:border-accent"
                  />
                </div>
              )}
              <div>
                <label className="block text-xs font-medium text-text-secondary mb-1">Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="engineer@company.com"
                  className="w-full px-3 py-2 text-sm bg-bg border border-border rounded text-text-primary focus:outline-none focus:border-accent"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-text-secondary mb-1">Password</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                  className="w-full px-3 py-2 text-sm bg-bg border border-border rounded text-text-primary focus:outline-none focus:border-accent"
                />
              </div>

              <button
                type="submit"
                className="w-full py-2 px-4 rounded bg-accent hover:bg-accent/90 text-white font-medium text-sm transition mt-2"
              >
                {authMode === "login" ? "Sign In" : "Register"}
              </button>
            </form>
          </div>
        ) : (
          /* Authenticated Telemetry Explorer */
          <div className="space-y-6">
            {/* Top Workspace & Project Selector Bar */}
            <div className="rounded-lg border border-border bg-surface p-4 flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-6">
                <div>
                  <span className="text-[10px] uppercase font-mono text-text-muted block">Workspace</span>
                  <select
                    value={activeWorkspace?.id || ""}
                    onChange={(e) => {
                      const ws = workspaces.find((w) => w.id === e.target.value);
                      if (ws) selectWorkspace(ws);
                    }}
                    className="px-2.5 py-1 text-xs bg-bg border border-border rounded text-text-primary font-medium"
                  >
                    {workspaces.map((ws) => (
                      <option key={ws.id} value={ws.id}>
                        {ws.name} ({ws.current_user_role})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <span className="text-[10px] uppercase font-mono text-text-muted block">Project</span>
                  <select
                    value={activeProject?.id || ""}
                    onChange={(e) => {
                      const p = projects.find((pr) => pr.id === e.target.value);
                      if (p) selectProject(p);
                    }}
                    className="px-2.5 py-1 text-xs bg-bg border border-border rounded text-text-primary font-medium"
                  >
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* View Switcher */}
              <div className="flex border border-border rounded p-0.5 bg-bg">
                <button
                  onClick={() => setActiveTab("explorer")}
                  className={`px-3 py-1 text-xs font-medium rounded ${
                    activeTab === "explorer" ? "bg-accent text-white" : "text-text-muted hover:text-text-primary"
                  }`}
                >
                  Telemetry Explorer
                </button>
                <button
                  onClick={() => setActiveTab("settings")}
                  className={`px-3 py-1 text-xs font-medium rounded ${
                    activeTab === "settings" ? "bg-accent text-white" : "text-text-muted hover:text-text-primary"
                  }`}
                >
                  Workspace Settings
                </button>
              </div>
            </div>

            {activeTab === "explorer" ? (
              /* Telemetry Explorer View */
              <div className="space-y-4">
                {/* Telemetry Tabs: Logs / Traces / Metrics */}
                <div className="flex border-b border-border gap-6">
                  {(["logs", "traces", "metrics"] as const).map((tab) => (
                    <button
                      key={tab}
                      onClick={() => {
                        setTelemetryTab(tab);
                        if (activeProject) loadTelemetry(activeProject.id, tab);
                      }}
                      className={`pb-3 text-sm font-medium border-b-2 capitalize transition ${
                        telemetryTab === tab
                          ? "border-accent text-accent font-semibold"
                          : "border-transparent text-text-muted hover:text-text-primary"
                      }`}
                    >
                      {tab}
                    </button>
                  ))}
                </div>

                {/* LOGS TAB */}
                {telemetryTab === "logs" && (
                  <div className="space-y-3">
                    {/* Controls */}
                    <div className="flex gap-3">
                      <input
                        type="text"
                        placeholder="Search log messages..."
                        value={logSearch}
                        onChange={(e) => setLogSearch(e.target.value)}
                        className="flex-1 px-3 py-1.5 text-xs bg-surface border border-border rounded text-text-primary"
                      />
                      <select
                        value={logFilterSeverity}
                        onChange={(e) => setLogFilterSeverity(e.target.value)}
                        className="px-3 py-1.5 text-xs bg-surface border border-border rounded text-text-primary"
                      >
                        <option value="">All Severities</option>
                        <option value="INFO">INFO</option>
                        <option value="WARN">WARN</option>
                        <option value="ERROR">ERROR</option>
                      </select>
                      <button
                        onClick={() => activeProject && loadTelemetry(activeProject.id, "logs")}
                        className="px-4 py-1.5 bg-accent text-white text-xs font-medium rounded"
                      >
                        Filter
                      </button>
                    </div>

                    {/* Log Stream */}
                    <div className="rounded border border-border bg-surface font-mono text-xs overflow-hidden">
                      <div className="bg-bg border-b border-border px-3 py-2 text-text-muted text-[11px] grid grid-cols-12">
                        <span className="col-span-3">Timestamp (UTC)</span>
                        <span className="col-span-2">Service</span>
                        <span className="col-span-1">Level</span>
                        <span className="col-span-6">Message Body</span>
                      </div>
                      <div className="divide-y divide-border max-h-[480px] overflow-y-auto">
                        {telemetryLoading ? (
                          <div className="p-8 text-center text-text-muted animate-pulse">Loading logs...</div>
                        ) : logs.length === 0 ? (
                          <div className="p-8 text-center text-text-muted">No logs matching criteria</div>
                        ) : (
                          logs.map((log, idx) => (
                            <div key={idx} className="px-3 py-2 hover:bg-bg/50 grid grid-cols-12 items-center">
                              <span className="col-span-3 text-text-muted text-[11px] truncate">
                                {new Date(log.timestamp).toLocaleTimeString()}
                              </span>
                              <span className="col-span-2 text-text-secondary truncate">{log.service_name}</span>
                              <span
                                className={`col-span-1 font-semibold ${
                                  log.severity_text === "ERROR"
                                    ? "text-danger"
                                    : log.severity_text === "WARN"
                                    ? "text-warning"
                                    : "text-success"
                                }`}
                              >
                                {log.severity_text}
                              </span>
                              <span className="col-span-6 text-text-primary truncate">{log.body}</span>
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  </div>
                )}

                {/* TRACES TAB */}
                {telemetryTab === "traces" && (
                  <div className="space-y-4">
                    {selectedTrace ? (
                      /* Trace Detail Waterfall View */
                      <div className="rounded border border-border bg-surface p-5 space-y-4">
                        <div className="flex items-center justify-between border-b border-border pb-3">
                          <div>
                            <button
                              onClick={() => setSelectedTrace(null)}
                              className="text-xs text-accent hover:underline mb-1 block"
                            >
                              &larr; Back to trace list
                            </button>
                            <h3 className="text-sm font-bold text-text-primary">
                              Trace: {selectedTrace.trace_id}
                            </h3>
                          </div>
                          <span
                            className={`px-2 py-0.5 text-xs font-mono rounded font-semibold ${
                              selectedTrace.status_code === "ERROR"
                                ? "bg-danger/10 text-danger border border-danger/30"
                                : "bg-success/10 text-success border border-success/30"
                            }`}
                          >
                            {selectedTrace.status_code} ({selectedTrace.duration_ms}ms)
                          </span>
                        </div>

                        {/* Span Waterfall */}
                        <div className="space-y-2">
                          <h4 className="text-xs font-semibold text-text-secondary uppercase">
                            Span Hierarchy ({selectedTrace.spans.length} spans)
                          </h4>
                          <div className="space-y-1.5 font-mono text-xs">
                            {selectedTrace.spans.map((span) => (
                              <div
                                key={span.span_id}
                                className={`p-2.5 rounded border border-border flex items-center justify-between ${
                                  span.parent_span_id ? "ml-6 bg-bg/60" : "bg-bg font-semibold"
                                }`}
                              >
                                <div>
                                  <span className="text-accent mr-2">[{span.service_name}]</span>
                                  <span className="text-text-primary">{span.span_name}</span>
                                </div>
                                <div className="flex items-center gap-4 text-text-muted text-[11px]">
                                  <span>{span.duration_ms}ms</span>
                                  <span
                                    className={span.status_code === "ERROR" ? "text-danger font-bold" : "text-success"}
                                  >
                                    {span.status_code}
                                  </span>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>

                        {/* Correlated Logs */}
                        {selectedTrace.correlated_logs.length > 0 && (
                          <div className="pt-3 border-t border-border space-y-2">
                            <h4 className="text-xs font-semibold text-text-secondary uppercase">
                              Correlated Logs ({selectedTrace.correlated_logs.length})
                            </h4>
                            <div className="divide-y divide-border bg-bg rounded border border-border text-xs font-mono">
                              {selectedTrace.correlated_logs.map((log, i) => (
                                <div key={i} className="p-2 flex gap-3">
                                  <span className="text-danger font-semibold">{log.severity_text}</span>
                                  <span className="text-text-primary">{log.body}</span>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    ) : (
                      /* Traces Table */
                      <div className="rounded border border-border bg-surface font-mono text-xs overflow-hidden">
                        <div className="bg-bg border-b border-border px-3 py-2 text-text-muted text-[11px] grid grid-cols-12">
                          <span className="col-span-3">Trace ID</span>
                          <span className="col-span-3">Root Operation</span>
                          <span className="col-span-2">Service</span>
                          <span className="col-span-2">Duration</span>
                          <span className="col-span-2 text-right">Spans</span>
                        </div>
                        <div className="divide-y divide-border max-h-[480px] overflow-y-auto">
                          {telemetryLoading ? (
                            <div className="p-8 text-center text-text-muted animate-pulse">Loading traces...</div>
                          ) : traces.length === 0 ? (
                            <div className="p-8 text-center text-text-muted">No traces found</div>
                          ) : (
                            traces.map((tr) => (
                              <div
                                key={tr.trace_id}
                                onClick={() => viewTraceDetail(tr.trace_id)}
                                className="px-3 py-2.5 hover:bg-bg/50 grid grid-cols-12 items-center cursor-pointer transition"
                              >
                                <span className="col-span-3 text-accent truncate">{tr.trace_id}</span>
                                <span className="col-span-3 text-text-primary truncate">{tr.root_span_name}</span>
                                <span className="col-span-2 text-text-secondary truncate">{tr.root_service_name}</span>
                                <span className="col-span-2 text-text-muted">{tr.duration_ms}ms</span>
                                <span className="col-span-2 text-right text-text-primary">{tr.span_count}</span>
                              </div>
                            ))
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* METRICS TAB */}
                {telemetryTab === "metrics" && (
                  <div className="space-y-4">
                    <div className="flex gap-3">
                      <input
                        type="text"
                        placeholder="Metric name (e.g. http_requests_total)"
                        value={metricQueryName}
                        onChange={(e) => setMetricQueryName(e.target.value)}
                        className="flex-1 px-3 py-1.5 text-xs bg-surface border border-border rounded text-text-primary"
                      />
                      <button
                        onClick={() => activeProject && loadTelemetry(activeProject.id, "metrics")}
                        className="px-4 py-1.5 bg-accent text-white text-xs font-medium rounded"
                      >
                        Query
                      </button>
                    </div>

                    <div className="rounded border border-border bg-surface p-5 space-y-3 font-mono text-xs">
                      {metrics.length === 0 ? (
                        <div className="py-8 text-center text-text-muted">No metric points found</div>
                      ) : (
                        metrics.map((s, idx) => (
                          <div key={idx} className="space-y-2">
                            <div className="flex justify-between items-center border-b border-border pb-2">
                              <span className="font-bold text-accent">{s.metric_name}</span>
                              <span className="text-text-muted">Unit: {s.unit}</span>
                            </div>
                            <div className="grid grid-cols-4 gap-2 pt-2">
                              {s.values.map((v, i) => (
                                <div key={i} className="p-2 bg-bg rounded border border-border text-center">
                                  <span className="text-text-muted block text-[10px]">
                                    {new Date(v.timestamp).toLocaleTimeString()}
                                  </span>
                                  <span className="text-text-primary font-bold text-sm">{v.value}</span>
                                </div>
                              ))}
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              /* Settings View: Workspaces, Projects, Members */
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="rounded-lg border border-border bg-surface p-5 space-y-4">
                  <h3 className="text-xs font-bold text-text-primary uppercase">Create Project</h3>
                  <form onSubmit={handleCreateProject} className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Project Name (e.g. Auth Service)"
                      value={newProjName}
                      onChange={(e) => setNewProjName(e.target.value)}
                      className="flex-1 px-3 py-1.5 text-xs bg-bg border border-border rounded text-text-primary"
                    />
                    <button type="submit" className="px-3 py-1.5 bg-accent text-white text-xs rounded">
                      Add
                    </button>
                  </form>
                </div>

                <div className="rounded-lg border border-border bg-surface p-5 space-y-4">
                  <h3 className="text-xs font-bold text-text-primary uppercase">Create Workspace</h3>
                  <form onSubmit={handleCreateWorkspace} className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Workspace Name"
                      value={newWsName}
                      onChange={(e) => setNewWsName(e.target.value)}
                      className="flex-1 px-3 py-1.5 text-xs bg-bg border border-border rounded text-text-primary"
                    />
                    <button type="submit" className="px-3 py-1.5 bg-accent text-white text-xs rounded">
                      Create
                    </button>
                  </form>
                </div>
              </div>
            )}
          </div>
        )}
      </main>

      <footer className="border-t border-border pt-4 text-xs text-text-muted flex justify-between">
        <span>TraceLens v0.1.0 (Phase 04 Verified)</span>
        <span>ClickHouse Analytical Query Engine</span>
      </footer>
    </div>
  );
}
