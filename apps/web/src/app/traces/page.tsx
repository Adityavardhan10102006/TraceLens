"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Search } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useApp } from "@/components/providers/AppProvider";
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  PageHeader,
  Select,
  SeverityBadge,
  StatusBadge,
} from "@/components/ui/primitives";
import { api, TraceDetail, TraceSummary } from "@/lib/api";

export default function TracesPage() {
  const { activeProject, getTimeWindowIso } = useApp();
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [selectedTrace, setSelectedTrace] = useState<TraceDetail | null>(null);
  const [serviceFilter, setServiceFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchTraces = useCallback(async () => {
    if (!activeProject) return;
    setLoading(true);
    setError(null);
    try {
      const { start_time, end_time } = getTimeWindowIso();
      const params: Record<string, string> = { start_time, end_time };
      if (serviceFilter.trim()) params.service = serviceFilter.trim();
      if (statusFilter) params.status_code = statusFilter;
      const res = await api.getTraces(activeProject.id, params);
      setTraces(res.data?.items || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to query traces");
    } finally {
      setLoading(false);
    }
  }, [activeProject, getTimeWindowIso, serviceFilter, statusFilter]);

  useEffect(() => {
    fetchTraces();
  }, [fetchTraces]);

  async function openTrace(traceId: string) {
    if (!activeProject) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getTraceDetail(activeProject.id, traceId);
      setSelectedTrace(res.data || null);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load trace detail");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AppShell>
      <PageHeader
        title="Distributed Traces"
        description={
          activeProject
            ? `Span waterfalls and trace latency for ${activeProject.name}`
            : "Select a project in the sidebar to inspect traces"
        }
      />

      {!activeProject ? (
        <EmptyState
          title="No Project Selected"
          description="Select or create a project to search distributed traces."
          action={
            <Link href="/projects">
              <Button>Go to Projects</Button>
            </Link>
          }
        />
      ) : selectedTrace ? (
        <Card className="p-5 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
            <div>
              <button
                type="button"
                onClick={() => setSelectedTrace(null)}
                className="inline-flex items-center gap-1 text-xs text-accent hover:underline mb-1"
              >
                <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
                Back to traces
              </button>
              <h2 className="text-sm font-mono font-semibold text-text-primary">
                Trace: {selectedTrace.trace_id}
              </h2>
              <p className="text-xs text-text-secondary">
                {selectedTrace.root_service_name} &bull; {selectedTrace.root_span_name}
              </p>
            </div>
            <div className="flex items-center gap-2 font-mono text-xs">
              <StatusBadge status={selectedTrace.status_code || "OK"} />
              <span className="text-text-secondary">{selectedTrace.duration_ms} ms</span>
            </div>
          </div>

          <div className="space-y-2">
            <h3 className="text-xs font-semibold uppercase text-text-secondary">
              Span Hierarchy ({selectedTrace.spans.length} spans)
            </h3>
            <div className="space-y-1.5 font-mono text-xs">
              {selectedTrace.spans.map((span) => (
                <div
                  key={span.span_id}
                  className={`p-2.5 rounded border border-border flex flex-wrap items-center justify-between gap-2 ${
                    span.parent_span_id ? "ml-6 bg-background" : "bg-surface-raised font-semibold"
                  }`}
                >
                  <div>
                    <span className="text-accent mr-2">[{span.service_name}]</span>
                    <span className="text-text-primary">{span.span_name}</span>
                  </div>
                  <div className="flex items-center gap-3 text-[11px]">
                    <span className="text-text-muted">{span.duration_ms} ms</span>
                    <StatusBadge status={span.status_code} />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {selectedTrace.correlated_logs.length > 0 && (
            <div className="pt-4 border-t border-border space-y-2">
              <h3 className="text-xs font-semibold uppercase text-text-secondary">
                Correlated Logs ({selectedTrace.correlated_logs.length})
              </h3>
              <div className="divide-y divide-border rounded border border-border bg-background font-mono text-xs">
                {selectedTrace.correlated_logs.map((log, idx) => (
                  <div key={idx} className="p-2.5 flex items-center gap-3">
                    <SeverityBadge severity={log.severity_text} />
                    <span className="text-text-primary">{log.body}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      ) : (
        <div className="space-y-4">
          <Card className="p-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                fetchTraces();
              }}
              className="flex flex-wrap items-end gap-3"
            >
              <div className="flex-1 min-w-[200px]">
                <Input
                  label="Service Name"
                  value={serviceFilter}
                  onChange={(e) => setServiceFilter(e.target.value)}
                  placeholder="e.g. checkout-api"
                />
              </div>
              <Select
                label="Status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="">All</option>
                <option value="OK">OK</option>
                <option value="ERROR">ERROR</option>
              </Select>
              <Button type="submit">
                <Search className="w-3.5 h-3.5" aria-hidden="true" />
                Search Traces
              </Button>
            </form>
          </Card>

          {loading ? (
            <LoadingState label="Searching traces..." />
          ) : error ? (
            <ErrorState message={error} onRetry={fetchTraces} />
          ) : traces.length === 0 ? (
            <EmptyState
              title="No Traces Found"
              description="No trace spans matched your query in the selected time window."
            />
          ) : (
            <Card className="overflow-x-auto">
              <table className="w-full text-left border-collapse font-mono text-xs">
                <thead>
                  <tr className="border-b border-border bg-background text-text-muted text-[11px]">
                    <th className="px-3 py-2.5">Trace ID</th>
                    <th className="px-3 py-2.5">Service</th>
                    <th className="px-3 py-2.5">Root Operation</th>
                    <th className="px-3 py-2.5">Status</th>
                    <th className="px-3 py-2.5 text-right">Duration</th>
                    <th className="px-3 py-2.5 text-right">Spans</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {traces.map((tr) => (
                    <tr
                      key={tr.trace_id}
                      onClick={() => openTrace(tr.trace_id)}
                      className="hover:bg-surface-raised cursor-pointer transition"
                    >
                      <td className="px-3 py-2.5 text-accent">{tr.trace_id}</td>
                      <td className="px-3 py-2.5 text-text-secondary">{tr.root_service_name}</td>
                      <td className="px-3 py-2.5 text-text-primary">{tr.root_span_name}</td>
                      <td className="px-3 py-2.5">
                        <StatusBadge status={tr.status_code} />
                      </td>
                      <td className="px-3 py-2.5 text-right text-text-secondary">
                        {tr.duration_ms} ms
                      </td>
                      <td className="px-3 py-2.5 text-right text-text-primary">{tr.span_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      )}
    </AppShell>
  );
}
