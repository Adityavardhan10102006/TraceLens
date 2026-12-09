"use client";

import React, { useState } from "react";
import Link from "next/link";
import { FolderKanban, KeyRound, Plus } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useApp } from "@/components/providers/AppProvider";
import {
  AlertBanner,
  Button,
  Card,
  EmptyState,
  Input,
  Modal,
  PageHeader,
} from "@/components/ui/primitives";
import { api } from "@/lib/api";

export default function ProjectsPage() {
  const { activeWorkspace, projects, canEdit, refreshProjects, selectProject } = useApp();
  const [modalOpen, setModalOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !name.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.createWorkspaceProject(activeWorkspace.id, {
        name: name.trim(),
        description: description.trim(),
      });
      await refreshProjects(activeWorkspace.id);
      selectProject({ ...res.data, description: description.trim() });
      setName("");
      setDescription("");
      setModalOpen(false);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create project");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Projects"
        description="Manage monitored services, ingestion keys, and telemetry boundaries."
        actions={
          canEdit && activeWorkspace ? (
            <Button onClick={() => setModalOpen(true)}>
              <Plus className="w-3.5 h-3.5" aria-hidden="true" />
              New Project
            </Button>
          ) : null
        }
      />

      {error && <AlertBanner variant="danger" message={error} onDismiss={() => setError(null)} />}

      {!activeWorkspace ? (
        <EmptyState
          title="No Active Workspace"
          description="Select or create a workspace in Settings first."
        />
      ) : projects.length === 0 ? (
        <EmptyState
          title="No Projects Yet"
          description="Create a project to generate OTLP ingestion keys and isolate telemetry."
          action={
            canEdit ? (
              <Button onClick={() => setModalOpen(true)}>Create First Project</Button>
            ) : undefined
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {projects.map((proj) => (
            <Card key={proj.id} className="p-5 flex flex-col justify-between gap-4">
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <FolderKanban className="w-4 h-4 text-accent" aria-hidden="true" />
                  <h2 className="text-sm font-semibold text-text-primary">{proj.name}</h2>
                </div>
                <p className="text-[11px] font-mono text-text-muted">slug: {proj.slug}</p>
                {proj.description && (
                  <p className="text-xs text-text-secondary line-clamp-2">{proj.description}</p>
                )}
              </div>

              <div className="pt-3 border-t border-border flex items-center justify-between">
                <Link
                  href={`/projects/${proj.id}`}
                  onClick={() => selectProject(proj)}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-accent hover:underline"
                >
                  <KeyRound className="w-3.5 h-3.5" aria-hidden="true" />
                  Ingestion Keys &amp; Details
                </Link>
                <Link
                  href="/logs"
                  onClick={() => selectProject(proj)}
                  className="text-xs text-text-secondary hover:text-text-primary"
                >
                  Logs &rarr;
                </Link>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Create Project">
        <form onSubmit={handleCreate} className="space-y-4">
          <Input
            label="Project Name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Checkout Service"
          />
          <Input
            label="Description (optional)"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Core payment and order APIs"
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={submitting}>
              Create Project
            </Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}
