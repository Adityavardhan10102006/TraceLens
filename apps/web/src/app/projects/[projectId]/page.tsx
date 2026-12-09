"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Copy, KeyRound, Plus, RefreshCw, Trash2 } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useApp } from "@/components/providers/AppProvider";
import {
  AlertBanner,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "@/components/ui/primitives";
import { api, IngestionKey } from "@/lib/api";

export default function ProjectDetailPage() {
  const params = useParams<{ projectId: string }>();
  const projectId = params.projectId;
  const { projects, canEdit, selectProject } = useApp();
  const project = projects.find((p) => p.id === projectId);

  const [keys, setKeys] = useState<IngestionKey[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [newKeyName, setNewKeyName] = useState("");
  const [revealedKey, setRevealedKey] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const loadKeys = useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listIngestionKeys(projectId);
      setKeys(res.data || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load ingestion keys");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    if (project) selectProject(project);
    loadKeys();
  }, [project, selectProject, loadKeys]);

  async function handleCreateKey(e: React.FormEvent) {
    e.preventDefault();
    if (!newKeyName.trim()) return;
    setCreating(true);
    setError(null);
    try {
      const res = await api.createIngestionKey(projectId, { name: newKeyName.trim() });
      setNewKeyName("");
      if (res.data.raw_key) setRevealedKey(res.data.raw_key);
      await loadKeys();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create ingestion key");
    } finally {
      setCreating(false);
    }
  }

  async function handleRotate(keyId: string) {
    setError(null);
    try {
      const res = await api.rotateIngestionKey(keyId);
      if (res.data.raw_key) setRevealedKey(res.data.raw_key);
      await loadKeys();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to rotate key");
    }
  }

  async function handleRevoke(keyId: string) {
    setError(null);
    try {
      await api.deleteIngestionKey(keyId);
      await loadKeys();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to revoke key");
    }
  }

  return (
    <AppShell>
      <PageHeader
        title={project?.name || "Project Details"}
        description={project?.description || `Project ID: ${projectId}`}
        actions={
          <div className="flex items-center gap-2">
            <Link href="/logs">
              <Button variant="secondary" size="sm">
                Logs
              </Button>
            </Link>
            <Link href="/traces">
              <Button variant="secondary" size="sm">
                Traces
              </Button>
            </Link>
            <Link href="/metrics">
              <Button variant="secondary" size="sm">
                Metrics
              </Button>
            </Link>
          </div>
        }
      />

      {error && <AlertBanner variant="danger" message={error} onDismiss={() => setError(null)} />}

      {revealedKey && (
        <Card className="p-4 border-warning/40 bg-warning/10 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold text-warning uppercase">
              Save Your Ingestion Key Now (Shown Once)
            </h3>
            <Button size="sm" variant="secondary" onClick={() => setRevealedKey(null)}>
              Dismiss
            </Button>
          </div>
          <div className="flex items-center gap-2">
            <code className="flex-1 p-2 rounded bg-background border border-border font-mono text-xs text-text-primary break-all">
              {revealedKey}
            </code>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => navigator.clipboard?.writeText(revealedKey)}
              aria-label="Copy ingestion key"
            >
              <Copy className="w-3.5 h-3.5" />
            </Button>
          </div>
        </Card>
      )}

      {canEdit && (
        <Card className="p-5">
          <form onSubmit={handleCreateKey} className="flex flex-wrap items-end gap-3">
            <div className="flex-1 min-w-[200px]">
              <Input
                label="Generate New Ingestion Key"
                required
                value={newKeyName}
                onChange={(e) => setNewKeyName(e.target.value)}
                placeholder="e.g. Production OTel Collector"
              />
            </div>
            <Button type="submit" loading={creating}>
              <Plus className="w-3.5 h-3.5" aria-hidden="true" />
              Create Key
            </Button>
          </form>
        </Card>
      )}

      <Card>
        <CardHeader title="Ingestion Keys" description="Authenticate OTLP ingestion via X-TraceLens-Key header." />
        {loading ? (
          <div className="p-6">
            <LoadingState label="Loading ingestion keys..." />
          </div>
        ) : error ? (
          <div className="p-6">
            <ErrorState message={error} onRetry={loadKeys} />
          </div>
        ) : keys.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title="No Ingestion Keys"
              description="Create an ingestion key above to stream telemetry to this project."
            />
          </div>
        ) : (
          <div className="divide-y divide-border font-mono text-xs">
            {keys.map((k) => (
              <div key={k.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <KeyRound className="w-4 h-4 text-accent" aria-hidden="true" />
                  <div>
                    <p className="font-sans font-semibold text-text-primary">{k.name}</p>
                    <p className="text-[11px] text-text-muted">
                      Prefix: {k.key_prefix}... &bull; Created{" "}
                      {new Date(k.created_at).toLocaleDateString()}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <StatusBadge status={k.status} />
                  {canEdit && (
                    <>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => handleRotate(k.id)}
                        aria-label={`Rotate key ${k.name}`}
                      >
                        <RefreshCw className="w-3 h-3" aria-hidden="true" />
                        Rotate
                      </Button>
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={() => handleRevoke(k.id)}
                        aria-label={`Revoke key ${k.name}`}
                      >
                        <Trash2 className="w-3 h-3" aria-hidden="true" />
                        Revoke
                      </Button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </AppShell>
  );
}
