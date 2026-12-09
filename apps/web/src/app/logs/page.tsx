"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RotateCcw, Search } from "lucide-react";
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
} from "@/components/ui/primitives";
import { api, LogRecord } from "@/lib/api";

export default function LogsPage() {
  const { activeProject, getTimeWindowIso } = useApp();
  const [logs, setLogs] = useState<LogRecord[]>([]);
  const [severity, setSeverity] = useState("");
  const [search, setSearch] = useState("");
  const [traceId, setTraceId] = useState("");
  const [nextCursor, setNextCursor] = useState<string | undefined>(undefined);
  const [totalCount, setTotalCount] = useState(0);
  const [selectedLog, setSelectedLog] = useState<LogRecord | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchLogs = useCallback(
    async (cursor?: string) => {
      if (!activeProject) return;
      setLoading(true);
      setError(null);
      try {
        const { start_time, end_time } = getTimeWindowIso();
        const params: Record<string, string> = { start_time, end_time };
        if (severity) params.severity = severity;
        if (search.trim()) params.search = search.trim();
        if (traceId.trim()) params.trace_id = traceId.trim();
        if (cursor) params.cursor = cursor;

        const res = await api.getLogs(activeProject.id, params);
        setLogs(res.data?.items || []);
        setNextCursor(res.data?.pagination?.next_cursor);
        setTotalCount(res.data?.pagination?.total_count || 0);
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Failed to query logs");
      } finally {
        setLoading(false);
      }
    },
    [activeProject, getTimeWindowIso, severity, search, traceId]
  );

  useEffect(() => {
    fetchLogs();
  }, [fetchLogs]);

  function handleReset() {
    setSeverity("");
    setSearch("");
    setTraceId("");
    setSelectedLog(null);
  }

  return (
    <AppShell>
      <PageHeader
        title="Log Explorer"
        description={
          activeProject
            ? `Structured logs for project ${activeProject.name}`
            : "Select a project in the sidebar to query logs"
        }
      />

      {!activeProject ? (
        <EmptyState
          title="No Project Selected"
          description="Create or select a project to explore ingested logs."
          action={
            <Link href="/projects">
              <Button>Go to Projects</Button>
            </Link>
          }
        />
      ) : (
        <div className="space-y-4">
          <Card className="p-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                fetchLogs();
              }}
              className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-end"
            >
              <div className="sm:col-span-5">
                <Input
                  label="Search Message Body"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="e.g. deadlock, timeout, 500"
                />
              </div>
              <div className="sm:col-span-3">
                <Input
                  label="Trace ID"
                  value={traceId}
                  onChange={(e) => setTraceId(e.target.value)}
                  placeholder="Optional trace_id"
                />
              </div>
              <div className="sm:col-span-2">
                <Select
                  label="Severity"
                  value={severity}
                  onChange={(e) => setSeverity(e.target.value)}
                  className="w-full"
                >
                  <option value="">All</option>
                  <option value="INFO">INFO</option>
                  <option value="WARN">WARN</option>
                  <option value="ERROR">ERROR</option>
                </Select>
              </div>
              <div className="sm:col-span-2 flex gap-2">
                <Button type="submit" className="flex-1">
                  <Search className="w-3.5 h-3.5" aria-hidden="true" />
                  Query
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={handleReset}
                  aria-label="Reset filters"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                </Button>
              </div>
            </form>
          </Card>

          {loading ? (
            <LoadingState label="Querying logs..." />
          ) : error ? (
            <ErrorState message={error} onRetry={() => fetchLogs()} />
          ) : logs.length === 0 ? (
            <EmptyState
              title="No Logs Found"
              description="No log records matched your filters in the selected time window."
            />
          ) : (
            <div className="space-y-3">
              <Card className="overflow-x-auto">
                <table className="w-full text-left border-collapse font-mono text-xs">
                  <thead>
                    <tr className="border-b border-border bg-background text-text-muted text-[11px]">
                      <th className="px-3 py-2.5">Timestamp</th>
                      <th className="px-3 py-2.5">Service</th>
                      <th className="px-3 py-2.5">Severity</th>
                      <th className="px-3 py-2.5">Body</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {logs.map((log, idx) => (
                      <tr
                        key={idx}
                        onClick={() => setSelectedLog(log)}
                        className="hover:bg-surface-raised cursor-pointer transition"
                      >
                        <td className="px-3 py-2 text-text-muted whitespace-nowrap">
                          {new Date(log.timestamp).toLocaleString()}
                        </td>
                        <td className="px-3 py-2 text-text-secondary whitespace-nowrap">
                          {log.service_name}
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap">
                          <SeverityBadge severity={log.severity_text} />
                        </td>
                        <td className="px-3 py-2 text-text-primary max-w-xl truncate">{log.body}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>

              <div className="flex items-center justify-between text-xs font-mono text-text-muted">
                <span>
                  Showing {logs.length} of {totalCount} log(s)
                </span>
                {nextCursor && (
                  <Button size="sm" variant="secondary" onClick={() => fetchLogs(nextCursor)}>
                    Next Page
                  </Button>
                )}
              </div>

              {selectedLog && (
                <Card className="p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-semibold uppercase text-text-secondary">
                      Log Record Attributes
                    </h3>
                    <Button size="sm" variant="ghost" onClick={() => setSelectedLog(null)}>
                      Close
                    </Button>
                  </div>
                  <pre className="p-3 rounded bg-background border border-border font-mono text-xs text-text-primary overflow-x-auto">
                    {JSON.stringify(selectedLog, null, 2)}
                  </pre>
                </Card>
              )}
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}
