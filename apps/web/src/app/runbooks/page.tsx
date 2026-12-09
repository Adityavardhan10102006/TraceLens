"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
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
} from "@/components/ui/primitives";
import { api, Runbook } from "@/lib/api";

export default function RunbooksPage() {
  const { activeWorkspace, canEdit } = useApp();
  const [runbooks, setRunbooks] = useState<Runbook[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [name, setName] = useState("");
  const [markdown, setMarkdown] = useState("## Remediation Steps\n1. Inspect recent errors.\n2. Check database pool.");

  const loadRunbooks = useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listRunbooks(activeWorkspace.id);
      setRunbooks(res.data || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load runbooks");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  useEffect(() => {
    loadRunbooks();
  }, [loadRunbooks]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !name.trim()) return;
    setError(null);
    try {
      await api.createRunbook(activeWorkspace.id, {
        name: name.trim(),
        content_markdown: markdown,
      });
      setName("");
      setModalOpen(false);
      await loadRunbooks();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create runbook");
    }
  }

  async function handleDelete(id: string) {
    try {
      await api.deleteRunbook(id);
      await loadRunbooks();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to delete runbook");
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Runbooks"
        description="Operational Markdown remediation guides linked to alerts and incidents."
        actions={
          canEdit && activeWorkspace ? (
            <Button onClick={() => setModalOpen(true)}>
              <Plus className="w-3.5 h-3.5" aria-hidden="true" />
              New Runbook
            </Button>
          ) : null
        }
      />

      {error && <AlertBanner variant="danger" message={error} onDismiss={() => setError(null)} />}

      {!activeWorkspace ? (
        <EmptyState title="No Active Workspace" description="Select a workspace first." />
      ) : loading ? (
        <LoadingState label="Loading runbooks..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadRunbooks} />
      ) : runbooks.length === 0 ? (
        <EmptyState
          title="No Runbooks Yet"
          description="Create an operational runbook to guide incident response and AI recommendations."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {runbooks.map((rb) => (
            <Card key={rb.id} className="p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-text-primary">{rb.name}</h2>
                {canEdit && (
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() => handleDelete(rb.id)}
                    aria-label={`Delete runbook ${rb.name}`}
                  >
                    <Trash2 className="w-3 h-3" aria-hidden="true" />
                  </Button>
                )}
              </div>
              <pre className="p-3 rounded bg-background border border-border font-mono text-xs text-text-secondary whitespace-pre-wrap">
                {rb.content_markdown}
              </pre>
            </Card>
          ))}
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Create Runbook">
        <form onSubmit={handleCreate} className="space-y-4">
          <Input
            label="Runbook Title"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Database Connection Pool Exhaustion"
          />
          <div className="space-y-1">
            <label htmlFor="runbook-markdown" className="block text-xs font-medium text-text-secondary">
              Markdown Content
            </label>
            <textarea
              id="runbook-markdown"
              rows={6}
              required
              value={markdown}
              onChange={(e) => setMarkdown(e.target.value)}
              className="w-full px-3 py-2 text-xs font-mono bg-background border border-border rounded-md text-text-primary focus:outline-none focus:border-accent"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit">Save Runbook</Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}
