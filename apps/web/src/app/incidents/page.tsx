"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Plus } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useApp } from "@/components/providers/AppProvider";
import {
  AlertBanner,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  PageHeader,
  Select,
  SeverityBadge,
  StatusBadge,
} from "@/components/ui/primitives";
import { api, Incident } from "@/lib/api";

export default function IncidentsPage() {
  const { activeWorkspace, activeProject, canEdit } = useApp();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [severity, setSeverity] = useState("high");

  const loadIncidents = useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const params: Record<string, string> = {};
      if (statusFilter) params.status = statusFilter;
      if (severityFilter) params.severity = severityFilter;
      const res = await api.listIncidents(activeWorkspace.id, params);
      setIncidents(res.data || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load incidents");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, statusFilter, severityFilter]);

  useEffect(() => {
    loadIncidents();
  }, [loadIncidents]);

  async function handleDeclare(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !title.trim()) return;
    setError(null);
    try {
      await api.createIncident(activeWorkspace.id, {
        title: title.trim(),
        description: description.trim() || undefined,
        severity,
        project_id: activeProject?.id,
      });
      setTitle("");
      setDescription("");
      setModalOpen(false);
      await loadIncidents();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to declare incident");
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Incidents"
        description="Track triggered incidents, lifecycle transitions, and evidence-grounded AI investigations."
        actions={
          canEdit && activeWorkspace ? (
            <Button onClick={() => setModalOpen(true)}>
              <Plus className="w-3.5 h-3.5" aria-hidden="true" />
              Declare Incident
            </Button>
          ) : null
        }
      />

      {error && <AlertBanner variant="danger" message={error} onDismiss={() => setError(null)} />}

      <Card className="p-4 flex flex-wrap gap-3 items-end">
        <Select label="Status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All Statuses</option>
          <option value="triggered">Triggered</option>
          <option value="acknowledged">Acknowledged</option>
          <option value="resolved">Resolved</option>
        </Select>
        <Select
          label="Severity"
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
        >
          <option value="">All Severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="warning">Warning</option>
          <option value="low">Low</option>
        </Select>
      </Card>

      {!activeWorkspace ? (
        <EmptyState title="No Active Workspace" description="Select a workspace first." />
      ) : loading ? (
        <LoadingState label="Loading incidents..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadIncidents} />
      ) : incidents.length === 0 ? (
        <EmptyState
          title="No Incidents Found"
          description="No incidents matched your filters in this workspace."
        />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-border bg-background text-text-muted font-mono text-[11px]">
                <th className="px-4 py-2.5">Title</th>
                <th className="px-4 py-2.5">Severity</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {incidents.map((inc) => (
                <tr key={inc.id} className="hover:bg-surface-raised">
                  <td className="px-4 py-3 font-medium">
                    <Link href={`/incidents/${inc.id}`} className="text-accent hover:underline">
                      {inc.title}
                    </Link>
                  </td>
                  <td className="px-4 py-3">
                    <SeverityBadge severity={inc.severity} />
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={inc.status} />
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-text-muted">
                    {new Date(inc.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Declare Incident">
        <form onSubmit={handleDeclare} className="space-y-4">
          <Input
            label="Incident Title"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. Payments API 500 Spike"
          />
          <Input
            label="Description (optional)"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Observed symptoms and affected endpoints"
          />
          <Select label="Severity" value={severity} onChange={(e) => setSeverity(e.target.value)} className="w-full">
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="warning">Warning</option>
            <option value="low">Low</option>
          </Select>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit">Declare Incident</Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}
