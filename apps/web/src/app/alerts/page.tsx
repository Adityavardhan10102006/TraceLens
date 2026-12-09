"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Play, Plus, Trash2 } from "lucide-react";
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
import { AlertRule, api } from "@/lib/api";

export default function AlertsPage() {
  const { activeWorkspace, activeProject, canEdit } = useApp();
  const [rules, setRules] = useState<AlertRule[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [name, setName] = useState("");
  const [metricTarget, setMetricTarget] = useState("http_request_duration_ms");
  const [operator, setOperator] = useState(">");
  const [threshold, setThreshold] = useState("500");
  const [severity, setSeverity] = useState("high");
  const [serviceName, setServiceName] = useState("");

  const loadRules = useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listAlerts(activeWorkspace.id);
      setRules(res.data || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load alert rules");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  useEffect(() => {
    loadRules();
  }, [loadRules]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !activeProject) return;
    setError(null);
    try {
      await api.createAlert(activeWorkspace.id, {
        name: name.trim(),
        project_id: activeProject.id,
        metric_target: metricTarget.trim(),
        condition_operator: operator,
        threshold: parseFloat(threshold) || 0,
        severity,
        service_name: serviceName.trim() || undefined,
      });
      setName("");
      setModalOpen(false);
      setNotice("Alert rule created.");
      await loadRules();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create alert rule");
    }
  }

  async function handleToggle(rule: AlertRule) {
    try {
      await api.updateAlert(rule.id, { is_enabled: !rule.is_enabled });
      await loadRules();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to toggle alert rule");
    }
  }

  async function handleEvaluateNow(ruleId: string) {
    setNotice(null);
    try {
      const res = await api.evaluateAlertNow(ruleId);
      setNotice(`Evaluation completed: state = ${res.data.status}`);
      await loadRules();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to evaluate rule");
    }
  }

  async function handleDelete(ruleId: string) {
    try {
      await api.deleteAlert(ruleId);
      await loadRules();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to delete rule");
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Alert Rules"
        description="Deterministic threshold rules evaluated against ClickHouse metrics."
        actions={
          canEdit && activeWorkspace && activeProject ? (
            <Button onClick={() => setModalOpen(true)}>
              <Plus className="w-3.5 h-3.5" aria-hidden="true" />
              New Alert Rule
            </Button>
          ) : null
        }
      />

      {notice && <AlertBanner variant="success" message={notice} onDismiss={() => setNotice(null)} />}
      {error && <AlertBanner variant="danger" message={error} onDismiss={() => setError(null)} />}

      {!activeWorkspace ? (
        <EmptyState title="No Active Workspace" description="Select a workspace first." />
      ) : loading ? (
        <LoadingState label="Loading alert rules..." />
      ) : error ? (
        <ErrorState message={error} onRetry={loadRules} />
      ) : rules.length === 0 ? (
        <EmptyState
          title="No Alert Rules"
          description="Create an alert rule to monitor metric thresholds and trigger incidents automatically."
        />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-left border-collapse font-mono text-xs">
            <thead>
              <tr className="border-b border-border bg-background text-text-muted text-[11px]">
                <th className="px-4 py-2.5">Rule Name</th>
                <th className="px-4 py-2.5">Condition</th>
                <th className="px-4 py-2.5">Severity</th>
                <th className="px-4 py-2.5">State</th>
                <th className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {rules.map((r) => (
                <tr key={r.id} className="hover:bg-surface-raised">
                  <td className="px-4 py-3 font-sans font-semibold text-text-primary">{r.name}</td>
                  <td className="px-4 py-3 text-text-secondary">
                    {r.aggregation}({r.metric_target}) {r.condition_operator} {r.threshold}
                  </td>
                  <td className="px-4 py-3">
                    <SeverityBadge severity={r.severity} />
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={r.current_state} />
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-2">
                      {canEdit && (
                        <>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => handleToggle(r)}
                          >
                            {r.is_enabled ? "Disable" : "Enable"}
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => handleEvaluateNow(r.id)}
                            aria-label={`Evaluate ${r.name}`}
                          >
                            <Play className="w-3 h-3" aria-hidden="true" />
                            Eval
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            onClick={() => handleDelete(r.id)}
                            aria-label={`Delete ${r.name}`}
                          >
                            <Trash2 className="w-3 h-3" aria-hidden="true" />
                          </Button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Create Alert Rule">
        <form onSubmit={handleCreate} className="space-y-4">
          <Input
            label="Rule Name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="High Checkout Latency"
          />
          <Input
            label="Metric Name"
            required
            value={metricTarget}
            onChange={(e) => setMetricTarget(e.target.value)}
          />
          <div className="grid grid-cols-2 gap-3">
            <Select label="Operator" value={operator} onChange={(e) => setOperator(e.target.value)} className="w-full">
              <option value=">">&gt;</option>
              <option value=">=">&gt;=</option>
              <option value="<">&lt;</option>
              <option value="<=">&lt;=</option>
              <option value="==">==</option>
            </Select>
            <Input
              label="Threshold"
              type="number"
              step="any"
              required
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Select label="Severity" value={severity} onChange={(e) => setSeverity(e.target.value)} className="w-full">
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="warning">Warning</option>
              <option value="low">Low</option>
            </Select>
            <Input
              label="Service (optional)"
              value={serviceName}
              onChange={(e) => setServiceName(e.target.value)}
              placeholder="checkout-api"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit">Create Rule</Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}
