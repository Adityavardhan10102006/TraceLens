"use client";

import React, { useCallback, useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useApp } from "@/components/providers/AppProvider";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  Input,
  PageHeader,
  Select,
} from "@/components/ui/primitives";
import { api, WorkspaceMember } from "@/lib/api";

export default function SettingsPage() {
  const { activeWorkspace, canAdmin, refreshWorkspaces, selectWorkspace } = useApp();
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [newWsName, setNewWsName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("engineer");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadMembers = useCallback(async () => {
    if (!activeWorkspace) return;
    try {
      const res = await api.listWorkspaceMembers(activeWorkspace.id);
      setMembers(res.data || []);
    } catch {
      setMembers([]);
    }
  }, [activeWorkspace]);

  useEffect(() => {
    loadMembers();
  }, [loadMembers]);

  async function handleCreateWorkspace(e: React.FormEvent) {
    e.preventDefault();
    if (!newWsName.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const res = await api.createWorkspace({ name: newWsName.trim() });
      setNewWsName("");
      await refreshWorkspaces();
      await selectWorkspace(res.data);
      setNotice(`Workspace '${res.data.name}' created.`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create workspace");
    }
  }

  async function handleAddMember(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !inviteEmail.trim()) return;
    setError(null);
    setNotice(null);
    try {
      await api.addWorkspaceMember(activeWorkspace.id, {
        email: inviteEmail.trim(),
        role: inviteRole,
      });
      setInviteEmail("");
      setNotice("Member added to workspace.");
      await loadMembers();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to add member");
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Workspace Settings"
        description="Manage workspaces, team membership, and RBAC roles."
      />

      {notice && <AlertBanner variant="success" message={notice} onDismiss={() => setNotice(null)} />}
      {error && <AlertBanner variant="danger" message={error} onDismiss={() => setError(null)} />}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="p-5 space-y-4">
          <h2 className="text-sm font-semibold text-text-primary">Create New Workspace</h2>
          <form onSubmit={handleCreateWorkspace} className="flex items-end gap-3">
            <div className="flex-1">
              <Input
                label="Workspace Name"
                required
                value={newWsName}
                onChange={(e) => setNewWsName(e.target.value)}
                placeholder="e.g. Production SRE"
              />
            </div>
            <Button type="submit">Create</Button>
          </form>

          {activeWorkspace && (
            <div className="pt-4 border-t border-border space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-text-muted">Active Workspace:</span>
                <span className="font-semibold text-text-primary">{activeWorkspace.name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-text-muted">Slug:</span>
                <span className="font-mono text-text-secondary">{activeWorkspace.slug}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-text-muted">Your Role:</span>
                <Badge variant="accent">{activeWorkspace.current_user_role || "member"}</Badge>
              </div>
            </div>
          )}
        </Card>

        <Card>
          <CardHeader title={`Team Members (${members.length})`} />
          <div className="p-5 space-y-4">
            <div className="divide-y divide-border">
              {members.map((m) => (
                <div key={m.id} className="py-2.5 flex items-center justify-between gap-2 text-xs">
                  <div>
                    <p className="font-medium text-text-primary">{m.user?.email || m.user_id}</p>
                    {m.user?.full_name && (
                      <p className="text-[11px] text-text-muted">{m.user.full_name}</p>
                    )}
                  </div>
                  <Badge variant="accent">{m.role}</Badge>
                </div>
              ))}
            </div>

            {canAdmin && activeWorkspace && (
              <form onSubmit={handleAddMember} className="pt-4 border-t border-border space-y-3">
                <h3 className="text-xs font-semibold text-text-secondary">Add Member</h3>
                <div className="flex flex-wrap items-end gap-2">
                  <div className="flex-1 min-w-[180px]">
                    <Input
                      label="User Email"
                      type="email"
                      required
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      placeholder="colleague@company.com"
                    />
                  </div>
                  <Select label="Role" value={inviteRole} onChange={(e) => setInviteRole(e.target.value)}>
                    <option value="viewer">Viewer</option>
                    <option value="engineer">Engineer</option>
                    <option value="admin">Admin</option>
                    <option value="owner">Owner</option>
                  </Select>
                  <Button type="submit">
                    <UserPlus className="w-3.5 h-3.5" aria-hidden="true" />
                    Add
                  </Button>
                </div>
              </form>
            )}
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
