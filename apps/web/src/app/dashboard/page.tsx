"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, Bell, BookOpen, FolderKanban } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useApp } from "@/components/providers/AppProvider";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  SeverityBadge,
  StatusBadge,
} from "@/components/ui/primitives";
import { AlertRule, api, Incident, Runbook } from "@/lib/api";

export default function DashboardPage() {
  const { activeWorkspace, projects } = useApp();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [alerts, setAlerts] = useState<AlertRule[]>([]);
  const [runbooks, setRunbooks] = useState<Runbook[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const [incRes, alertRes, rbRes] = await Promise.all([
        api.listIncidents(activeWorkspace.id),
        api.listAlerts(activeWorkspace.id),
        api.listRunbooks(activeWorkspace.id),
      ]);
      setIncidents(incRes.data || []);
      setAlerts(alertRes.data || []);
      setRunbooks(rbRes.data || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load workspace overview");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const activeIncidents = incidents.filter((i) => i.status !== "resolved");
  const firingAlerts = alerts.filter((a) => a.current_state === "firing");

  return (
    <AppShell>
      <PageHeader
        title="Workspace Overview"
        description={
          activeWorkspace
            ? `Operational summary for ${activeWorkspace.name}`
            : "Select or create a workspace to begin monitoring"
        }
        actions={
          <Link href="/incidents">
            <Button variant="secondary" size="sm">
              View All Incidents
            </Button>
          </Link>
        }
      />

      {!activeWorkspace ? (
        <EmptyState
          title="No Workspace Selected"
          description="Create your first workspace in Settings to organize projects, alerts, and incidents."
          action={
            <Link href="/settings">
              <Button>Go to Settings</Button>
            </Link>
          }
        />
      ) : loading ? (
        <LoadingState label="Loading workspace overview..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadOverview} />
      ) : (
        <div className="space-y-6">
          {/* Summary KPI Cards (100% real backend counts) */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="p-4 space-y-1">
              <div className="flex items-center justify-between text-xs text-text-muted">
                <span>Active Incidents</span>
                <AlertTriangle className="w-4 h-4 text-danger" aria-hidden="true" />
              </div>
              <p className="text-2xl font-mono font-semibold text-text-primary">
                {activeIncidents.length}
              </p>
              <p className="text-[11px] text-text-muted">{incidents.length} total recorded</p>
            </Card>

            <Card className="p-4 space-y-1">
              <div className="flex items-center justify-between text-xs text-text-muted">
                <span>Alert Rules</span>
                <Bell className="w-4 h-4 text-warning" aria-hidden="true" />
              </div>
              <p className="text-2xl font-mono font-semibold text-text-primary">{alerts.length}</p>
              <p className="text-[11px] text-text-muted">{firingAlerts.length} currently firing</p>
            </Card>

            <Card className="p-4 space-y-1">
              <div className="flex items-center justify-between text-xs text-text-muted">
                <span>Projects</span>
                <FolderKanban className="w-4 h-4 text-accent" aria-hidden="true" />
              </div>
              <p className="text-2xl font-mono font-semibold text-text-primary">{projects.length}</p>
              <p className="text-[11px] text-text-muted">Scoped to {activeWorkspace.slug}</p>
            </Card>

            <Card className="p-4 space-y-1">
              <div className="flex items-center justify-between text-xs text-text-muted">
                <span>Runbooks</span>
                <BookOpen className="w-4 h-4 text-info" aria-hidden="true" />
              </div>
              <p className="text-2xl font-mono font-semibold text-text-primary">{runbooks.length}</p>
              <p className="text-[11px] text-text-muted">Operational playbooks</p>
            </Card>
          </div>

          {/* Onboarding CTA if no projects yet */}
          {projects.length === 0 && (
            <EmptyState
              title="Ready for Telemetry Onboarding"
              description="Create a project and generate an ingestion key to start streaming OpenTelemetry logs, traces, and metrics."
              action={
                <Link href="/projects">
                  <Button>Create First Project</Button>
                </Link>
              }
            />
          )}

          {/* Recent Incidents & Active Alert Rules */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card>
              <CardHeader
                title="Recent Incidents"
                actions={
                  <Link href="/incidents" className="text-xs text-accent hover:underline">
                    View all
                  </Link>
                }
              />
              <div className="divide-y divide-border">
                {incidents.length === 0 ? (
                  <p className="p-6 text-xs text-text-muted text-center">
                    No incidents recorded in this workspace.
                  </p>
                ) : (
                  incidents.slice(0, 5).map((inc) => (
                    <Link
                      key={inc.id}
                      href={`/incidents/${inc.id}`}
                      className="px-5 py-3 flex items-center justify-between gap-3 hover:bg-surface-raised transition"
                    >
                      <div className="min-w-0">
                        <p className="text-xs font-medium text-text-primary truncate">{inc.title}</p>
                        <p className="text-[11px] font-mono text-text-muted mt-0.5">
                          {new Date(inc.created_at).toLocaleString()}
                        </p>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <SeverityBadge severity={inc.severity} />
                        <StatusBadge status={inc.status} />
                      </div>
                    </Link>
                  ))
                )}
              </div>
            </Card>

            <Card>
              <CardHeader
                title="Configured Alert Rules"
                actions={
                  <Link href="/alerts" className="text-xs text-accent hover:underline">
                    Manage
                  </Link>
                }
              />
              <div className="divide-y divide-border">
                {alerts.length === 0 ? (
                  <p className="p-6 text-xs text-text-muted text-center">
                    No alert rules configured yet.
                  </p>
                ) : (
                  alerts.slice(0, 5).map((rule) => (
                    <div
                      key={rule.id}
                      className="px-5 py-3 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <p className="text-xs font-medium text-text-primary truncate">{rule.name}</p>
                        <p className="text-[11px] font-mono text-text-muted mt-0.5">
                          {rule.aggregation}({rule.metric_target}) {rule.condition_operator}{" "}
                          {rule.threshold}
                        </p>
                      </div>
                      <StatusBadge status={rule.current_state} />
                    </div>
                  ))
                )}
              </div>
            </Card>
          </div>
        </div>
      )}
    </AppShell>
  );
}
