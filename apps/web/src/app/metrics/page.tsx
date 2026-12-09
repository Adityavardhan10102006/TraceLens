"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Search } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { MetricChart } from "@/components/charts/MetricChart";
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
} from "@/components/ui/primitives";
import { api, MetricSeries } from "@/lib/api";

export default function MetricsPage() {
  const { activeProject, getTimeWindowIso } = useApp();
  const [metricName, setMetricName] = useState("http_request_duration_ms");
  const [service, setService] = useState("");
  const [aggregation, setAggregation] = useState("avg");
  const [series, setSeries] = useState<MetricSeries[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const queryMetrics = useCallback(async () => {
    if (!activeProject || !metricName.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const { start_time, end_time } = getTimeWindowIso();
      const params: Record<string, string> = {
        metric_name: metricName.trim(),
        aggregation,
        start_time,
        end_time,
      };
      if (service.trim()) params.service = service.trim();
      const res = await api.getMetrics(activeProject.id, params);
      setSeries(res.data?.series || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to query metrics");
    } finally {
      setLoading(false);
    }
  }, [activeProject, metricName, service, aggregation, getTimeWindowIso]);

  useEffect(() => {
    queryMetrics();
  }, [queryMetrics]);

  return (
    <AppShell>
      <PageHeader
        title="Metrics Explorer"
        description="Query time-series metrics with Recharts visualization."
      />

      {!activeProject ? (
        <EmptyState
          title="No Project Selected"
          description="Select or create a project to query metric time series."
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
                queryMetrics();
              }}
              className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-end"
            >
              <div className="sm:col-span-5">
                <Input
                  label="Metric Name"
                  required
                  value={metricName}
                  onChange={(e) => setMetricName(e.target.value)}
                  placeholder="http_request_duration_ms"
                />
              </div>
              <div className="sm:col-span-3">
                <Input
                  label="Service (optional)"
                  value={service}
                  onChange={(e) => setService(e.target.value)}
                  placeholder="checkout-api"
                />
              </div>
              <div className="sm:col-span-2">
                <Select
                  label="Aggregation"
                  value={aggregation}
                  onChange={(e) => setAggregation(e.target.value)}
                  className="w-full"
                >
                  <option value="avg">avg</option>
                  <option value="sum">sum</option>
                  <option value="min">min</option>
                  <option value="max">max</option>
                  <option value="count">count</option>
                </Select>
              </div>
              <div className="sm:col-span-2">
                <Button type="submit" className="w-full">
                  <Search className="w-3.5 h-3.5" aria-hidden="true" />
                  Query
                </Button>
              </div>
            </form>
          </Card>

          {loading ? (
            <LoadingState label="Querying metrics..." />
          ) : error ? (
            <ErrorState message={error} onRetry={queryMetrics} />
          ) : series.length === 0 ? (
            <EmptyState
              title="No Metric Series"
              description="No matching metric series returned for the selected query."
            />
          ) : (
            <div className="space-y-4">
              {series.map((s, idx) => (
                <MetricChart key={idx} series={s} />
              ))}
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}
