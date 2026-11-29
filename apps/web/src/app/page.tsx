"use client";

import { useEffect, useState } from "react";
import { api, User, Workspace, WorkspaceMember } from "@/lib/api";

export default function HomePage() {
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspace, setActiveWorkspace] = useState<Workspace | null>(null);
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Form states
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");

  // Workspace creation form
  const [newWsName, setNewWsName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("engineer");

  // Load session on mount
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
      if (err instanceof Error) {
        setErrorMessage(err.message);
      }
    }
  }

  async function selectWorkspace(ws: Workspace) {
    setActiveWorkspace(ws);
    try {
      const res = await api.listWorkspaceMembers(ws.id);
      setMembers(res.data || []);
    } catch {
      setMembers([]);
    }
  }

  async function handleAuthSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);
    try {
      if (authMode === "register") {
        const res = await api.register({ email, password, full_name: fullName });
        setCurrentUser(res.data.user);
        setSuccessMessage("Account created successfully!");
      } else {
        const res = await api.login({ email, password });
        setCurrentUser(res.data.user);
        setSuccessMessage("Welcome back!");
      }
      setEmail("");
      setPassword("");
      setFullName("");
      await loadWorkspaces();
    } catch (err: unknown) {
      if (err instanceof Error) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Authentication failed");
      }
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
      setSuccessMessage("Logged out securely.");
    }
  }

  async function handleCreateWorkspace(e: React.FormEvent) {
    e.preventDefault();
    if (!newWsName.trim()) return;
    setErrorMessage(null);
    try {
      const res = await api.createWorkspace({ name: newWsName });
      setNewWsName("");
      setSuccessMessage(`Workspace '${res.data.name}' created!`);
      await loadWorkspaces();
      selectWorkspace(res.data);
    } catch (err: unknown) {
      if (err instanceof Error) {
        setErrorMessage(err.message);
      }
    }
  }

  async function handleAddMember(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !inviteEmail.trim()) return;
    setErrorMessage(null);
    try {
      await api.addWorkspaceMember(activeWorkspace.id, {
        email: inviteEmail,
        role: inviteRole,
      });
      setInviteEmail("");
      setSuccessMessage("Member added to workspace!");
      selectWorkspace(activeWorkspace);
    } catch (err: unknown) {
      if (err instanceof Error) {
        setErrorMessage(err.message);
      }
    }
  }

  return (
    <div className="flex-1 flex flex-col p-6 sm:p-12 max-w-6xl mx-auto w-full">
      {/* Header */}
      <header className="border-b border-border pb-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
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
            <span className="text-accent font-semibold">03 Auth & Ingestion</span>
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
      {successMessage && (
        <div className="mt-4 p-3 bg-success/10 border border-success/30 rounded text-xs text-success">
          {successMessage}
        </div>
      )}

      {/* Main Content Area */}
      <main className="my-8 flex-1">
        {loading ? (
          <div className="py-20 text-center font-mono text-sm text-text-muted animate-pulse">
            Verifying secure session...
          </div>
        ) : !currentUser ? (
          /* Authentication Screen */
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
                  <label className="block text-xs font-medium text-text-secondary mb-1">
                    Full Name
                  </label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Ada Lovelace"
                    className="w-full px-3 py-2 text-sm bg-bg border border-border rounded focus:outline-none focus:border-accent text-text-primary"
                  />
                </div>
              )}
              <div>
                <label className="block text-xs font-medium text-text-secondary mb-1">
                  Email Address
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="engineer@company.com"
                  className="w-full px-3 py-2 text-sm bg-bg border border-border rounded focus:outline-none focus:border-accent text-text-primary"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-text-secondary mb-1">
                  Password
                </label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                  className="w-full px-3 py-2 text-sm bg-bg border border-border rounded focus:outline-none focus:border-accent text-text-primary"
                />
              </div>

              <button
                type="submit"
                className="w-full py-2 px-4 rounded bg-accent hover:bg-accent/90 text-white font-medium text-sm transition mt-2"
              >
                {authMode === "login" ? "Sign In" : "Register Organization Account"}
              </button>
            </form>
          </div>
        ) : (
          /* Authenticated Workspace & Access View */
          <div className="space-y-8">
            {/* Identity Banner */}
            <div className="rounded-lg border border-border bg-surface p-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold text-text-primary">
                  {currentUser.full_name || currentUser.email}
                </h2>
                <p className="text-xs font-mono text-text-muted mt-0.5">
                  User ID: {currentUser.id} &bull; {currentUser.email}
                </p>
              </div>

              {/* Workspace Selector */}
              <div className="flex items-center gap-3">
                <label className="text-xs text-text-secondary">Workspace:</label>
                <select
                  value={activeWorkspace?.id || ""}
                  onChange={(e) => {
                    const ws = workspaces.find((w) => w.id === e.target.value);
                    if (ws) selectWorkspace(ws);
                  }}
                  className="px-3 py-1.5 text-xs bg-bg border border-border rounded text-text-primary focus:outline-none focus:border-accent"
                >
                  {workspaces.map((ws) => (
                    <option key={ws.id} value={ws.id}>
                      {ws.name} ({ws.current_user_role})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Workspace & RBAC Management Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Workspace Details & Creation */}
              <div className="rounded-lg border border-border bg-surface p-6 space-y-4">
                <h3 className="text-sm font-semibold text-text-primary uppercase tracking-wider">
                  Active Workspace
                </h3>
                {activeWorkspace ? (
                  <div className="space-y-2 text-xs">
                    <div className="flex justify-between py-1 border-b border-border">
                      <span className="text-text-muted">Name:</span>
                      <span className="font-semibold text-text-primary">{activeWorkspace.name}</span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-border">
                      <span className="text-text-muted">Slug:</span>
                      <span className="font-mono text-text-primary">{activeWorkspace.slug}</span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-border">
                      <span className="text-text-muted">Your Role:</span>
                      <span className="font-mono font-semibold uppercase text-accent">
                        {activeWorkspace.current_user_role}
                      </span>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-text-muted">No workspaces yet. Create one below.</p>
                )}

                {/* Create Workspace */}
                <form onSubmit={handleCreateWorkspace} className="pt-4 border-t border-border space-y-3">
                  <h4 className="text-xs font-medium text-text-secondary">Create New Workspace</h4>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Organization or Team name"
                      value={newWsName}
                      onChange={(e) => setNewWsName(e.target.value)}
                      className="flex-1 px-3 py-1.5 text-xs bg-bg border border-border rounded text-text-primary focus:outline-none focus:border-accent"
                    />
                    <button
                      type="submit"
                      className="px-3 py-1.5 rounded bg-accent hover:bg-accent/90 text-white text-xs font-medium"
                    >
                      Create
                    </button>
                  </div>
                </form>
              </div>

              {/* Members & RBAC */}
              <div className="rounded-lg border border-border bg-surface p-6 space-y-4">
                <h3 className="text-sm font-semibold text-text-primary uppercase tracking-wider">
                  Team Members ({members.length})
                </h3>

                <div className="max-h-48 overflow-y-auto space-y-2 pr-1">
                  {members.map((m) => (
                    <div
                      key={m.id}
                      className="flex items-center justify-between p-2 rounded bg-bg border border-border text-xs"
                    >
                      <div>
                        <span className="font-medium text-text-primary">
                          {m.user?.email || m.user_id}
                        </span>
                        {m.user?.full_name && (
                          <span className="text-text-muted block text-[10px]">
                            {m.user.full_name}
                          </span>
                        )}
                      </div>
                      <span className="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-accent/10 text-accent font-semibold border border-accent/20">
                        {m.role}
                      </span>
                    </div>
                  ))}
                </div>

                {/* Add Member Form (Admin/Owner only) */}
                {activeWorkspace && ["owner", "admin"].includes(activeWorkspace.current_user_role || "") && (
                  <form onSubmit={handleAddMember} className="pt-4 border-t border-border space-y-3">
                    <h4 className="text-xs font-medium text-text-secondary">Add / Invite Team Member</h4>
                    <div className="flex gap-2">
                      <input
                        type="email"
                        placeholder="colleague@company.com"
                        value={inviteEmail}
                        onChange={(e) => setInviteEmail(e.target.value)}
                        className="flex-1 px-3 py-1.5 text-xs bg-bg border border-border rounded text-text-primary focus:outline-none focus:border-accent"
                      />
                      <select
                        value={inviteRole}
                        onChange={(e) => setInviteRole(e.target.value)}
                        className="px-2 py-1.5 text-xs bg-bg border border-border rounded text-text-primary focus:outline-none focus:border-accent"
                      >
                        <option value="viewer">Viewer</option>
                        <option value="engineer">Engineer</option>
                        <option value="admin">Admin</option>
                        <option value="owner">Owner</option>
                      </select>
                      <button
                        type="submit"
                        className="px-3 py-1.5 rounded bg-accent hover:bg-accent/90 text-white text-xs font-medium"
                      >
                        Add
                      </button>
                    </div>
                  </form>
                )}
              </div>
            </div>
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="border-t border-border pt-4 text-xs text-text-muted flex justify-between">
        <span>TraceLens v0.1.0 (Phase 03 Verified)</span>
        <span>Secure HttpOnly Cookie Authentication</span>
      </footer>
    </div>
  );
}
