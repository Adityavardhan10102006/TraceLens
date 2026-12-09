"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Bot, RefreshCw } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useApp } from "@/components/providers/AppProvider";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorState,
  Input,
  LoadingState,
  PageHeader,
  SeverityBadge,
  StatusBadge,
} from "@/components/ui/primitives";
import { AIInvestigation, api, Incident } from "@/lib/api";

export default function IncidentDetailPage() {
  const params = useParams<{ incidentId: string }>();
  const incidentId = params.incidentId;
  const { canEdit } = useApp();

  const [incident, setIncident] = useState<Incident | null>(null);
  const [investigations, setInvestigations] = useState<AIInvestigation[]>([]);
  const [evidenceItems, setEvidenceItems] = useState<
    Array<{ evidence_id: string; source_type: string; timestamp: string; service_name?: string; content: unknown }>
  >([]);
  const [loading, setLoading] = useState(true);
  const [invLoading, setInvLoading] = useState(false);
  const [resolutionNotes, setResolutionNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!incidentId) return;
    setLoading(true);
    setError(null);
    try {
      const [incRes, invRes] = await Promise.all([
        api.getIncident(incidentId),
        api.listInvestigations(incidentId),
      ]);
      setIncident(incRes.data);
      setInvestigations(invRes.data || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load incident");
    } finally {
      setLoading(false);
    }
  }, [incidentId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function handleAck() {
    setError(null);
    try {
      const res = await api.acknowledgeIncident(incidentId);
      setIncident(res.data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to acknowledge");
    }
  }

  async function handleResolve() {
    setError(null);
    try {
      const res = await api.resolveIncident(incidentId, resolutionNotes || undefined);
      setResolutionNotes("");
      setIncident(res.data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to resolve");
    }
  }

  async function handleReopen() {
    setError(null);
    try {
      const res = await api.reopenIncident(incidentId);
      setIncident(res.data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to reopen");
    }
  }

  async function handleStartInvestigation() {
    setInvLoading(true);
    setError(null);
    try {
      await api.startInvestigation(incidentId);
      const invRes = await api.listInvestigations(incidentId);
      setInvestigations(invRes.data || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to start investigation");
    } finally {
      setInvLoading(false);
    }
  }

  async function handleRetryInvestigation(invId: string) {
    setInvLoading(true);
    setError(null);
    try {
      await api.retryInvestigation(invId);
      const invRes = await api.listInvestigations(incidentId);
      setInvestigations(invRes.data || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to retry investigation");
    } finally {
      setInvLoading(false);
    }
  }

  async function handleInspectEvidence(invId: string) {
    try {
      const res = await api.getInvestigationEvidence(invId);
      setEvidenceItems(res.data?.evidence_items || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load evidence bundle");
    }
  }

  return (
    <AppShell>
      <div>
        <Link href="/incidents" className="inline-flex items-center gap-1 text-xs text-accent hover:underline mb-3">
          <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
          Back to Incidents
        </Link>
      </div>

      {error && <AlertBanner variant="danger" message={error} onDismiss={() => setError(null)} />}

      {loading ? (
        <LoadingState label="Loading incident details..." />
      ) : !incident ? (
        <ErrorState message={error || "Incident not found"} onRetry={loadData} />
      ) : (
        <div className="space-y-6">
          <PageHeader
            title={incident.title}
            description={incident.description || `Incident ID: ${incident.id}`}
            actions={
              <div className="flex items-center gap-2">
                <SeverityBadge severity={incident.severity} />
                <StatusBadge status={incident.status} />
              </div>
            }
          />

          {/* Lifecycle Controls */}
          {canEdit && (
            <Card className="p-4 flex flex-wrap items-center gap-3">
              {(incident.status === "triggered" || incident.status === "open") && (
                <Button variant="secondary" onClick={handleAck}>
                  Acknowledge Incident
                </Button>
              )}
              {incident.status !== "resolved" ? (
                <div className="flex flex-wrap items-center gap-2">
                  <Input
                    value={resolutionNotes}
                    onChange={(e) => setResolutionNotes(e.target.value)}
                    placeholder="Resolution notes..."
                    aria-label="Resolution notes"
                  />
                  <Button onClick={handleResolve}>Resolve Incident</Button>
                </div>
              ) : (
                <Button variant="danger" onClick={handleReopen}>
                  Reopen Incident
                </Button>
              )}
            </Card>
          )}

          {/* AI Investigation Panel */}
          <Card>
            <CardHeader
              title="Evidence-Grounded AI Investigation"
              description="Analyzes redacted incident metadata, telemetry, and runbooks with strict citation verification."
              actions={
                canEdit ? (
                  <Button onClick={handleStartInvestigation} loading={invLoading}>
                    <Bot className="w-3.5 h-3.5" aria-hidden="true" />
                    Run AI Investigation
                  </Button>
                ) : null
              }
            />
            <div className="p-5 space-y-4">
              {investigations.length === 0 ? (
                <p className="text-xs text-text-muted">
                  No AI investigations have been run for this incident yet.
                </p>
              ) : (
                investigations.map((inv) => (
                  <div key={inv.id} className="rounded-md border border-border bg-background p-4 space-y-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2.5">
                      <div className="flex items-center gap-2 font-mono">
                        <StatusBadge status={inv.status} />
                        <span className="text-text-muted">
                          {inv.provider} / {inv.model}
                        </span>
                        {inv.redaction_summary && (
                          <span className="text-text-muted">
                            &bull; Redacted {inv.redaction_summary.total_redactions} secret(s)
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        <Button size="sm" variant="secondary" onClick={() => handleInspectEvidence(inv.id)}>
                          Inspect Evidence
                        </Button>
                        {canEdit && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => handleRetryInvestigation(inv.id)}
                            disabled={invLoading}
                          >
                            <RefreshCw className="w-3 h-3" aria-hidden="true" />
                            Retry
                          </Button>
                        )}
                      </div>
                    </div>

                    {inv.error_message && (
                      <AlertBanner variant="danger" message={inv.error_message} />
                    )}

                    {inv.structured_result && (
                      <div className="space-y-4">
                        <div>
                          <p className="text-[11px] font-mono uppercase text-text-muted mb-1">
                            Executive Summary ({inv.structured_result.severity_assessment})
                          </p>
                          <p className="text-text-primary leading-relaxed">
                            {inv.structured_result.executive_summary}
                          </p>
                        </div>

                        {inv.structured_result.hypotheses.length > 0 && (
                          <div className="space-y-2">
                            <p className="text-[11px] font-mono uppercase text-text-muted">
                              Hypotheses
                            </p>
                            {inv.structured_result.hypotheses.map((h) => (
                              <div key={h.hypothesis_id} className="p-3 rounded border border-border bg-surface space-y-1.5">
                                <div className="flex items-center justify-between gap-2">
                                  <span className="font-semibold text-text-primary">
                                    [{h.hypothesis_id}] {h.description}
                                  </span>
                                  <Badge variant="accent">
                                    {Math.round(h.confidence * 100)}% confidence
                                  </Badge>
                                </div>
                                {h.uncertainty_explanation && (
                                  <p className="text-[11px] text-text-secondary">
                                    Uncertainty: {h.uncertainty_explanation}
                                  </p>
                                )}
                                <div className="flex flex-wrap gap-1.5 pt-1">
                                  {h.supporting_evidence_ids.map((eid) => (
                                    <Badge key={eid} variant="success">+{eid}</Badge>
                                  ))}
                                  {h.contradicting_evidence_ids.map((eid) => (
                                    <Badge key={eid} variant="danger">-{eid}</Badge>
                                  ))}
                                </div>
                              </div>
                            ))}
                          </div>
                        )}

                        {inv.structured_result.recommended_actions.length > 0 && (
                          <div className="space-y-2">
                            <p className="text-[11px] font-mono uppercase text-text-muted">
                              Recommended Actions
                            </p>
                            {inv.structured_result.recommended_actions.map((act, idx) => (
                              <div key={idx} className="p-3 rounded border border-border bg-surface space-y-1">
                                <div className="flex items-center gap-2">
                                  <SeverityBadge severity={act.priority} />
                                  <span className="font-semibold text-text-primary">{act.action}</span>
                                </div>
                                <p className="text-text-secondary">{act.reason}</p>
                              </div>
                            ))}
                          </div>
                        )}

                        {inv.structured_result.limitations.length > 0 && (
                          <p className="text-[11px] text-text-muted">
                            <span className="font-semibold">Limitations:</span>{" "}
                            {inv.structured_result.limitations.join("; ")}
                          </p>
                        )}
                      </div>
                    )}

                    {evidenceItems.length > 0 && (
                      <div className="pt-3 border-t border-border space-y-2">
                        <p className="text-[11px] font-mono uppercase text-text-muted">
                          Redacted Evidence Bundle ({evidenceItems.length} items)
                        </p>
                        <div className="max-h-56 overflow-y-auto space-y-1.5 font-mono text-[11px]">
                          {evidenceItems.map((item) => (
                            <div key={item.evidence_id} className="p-2 rounded border border-border bg-surface">
                              <span className="text-accent font-semibold mr-2">{item.evidence_id}</span>
                              <span className="text-text-muted mr-2">[{item.source_type}]</span>
                              <span className="text-text-secondary">{item.service_name || "workspace"}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </Card>

          {/* Incident Event Timeline */}
          <Card>
            <CardHeader title={`Incident Timeline (${incident.events?.length || 0})`} />
            <div className="divide-y divide-border font-mono text-xs">
              {(incident.events || []).map((ev) => (
                <div key={ev.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="text-accent font-semibold mr-2">{ev.event_type}</span>
                    <span className="text-text-muted">({ev.actor_type})</span>
                  </div>
                  <span className="text-[11px] text-text-muted">
                    {new Date(ev.created_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
