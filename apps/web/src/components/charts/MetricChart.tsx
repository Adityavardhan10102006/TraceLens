"use client";

import React from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { MetricSeries } from "@/lib/api";
import { EmptyState } from "@/components/ui/primitives";

export function MetricChart({ series }: { series: MetricSeries }) {
  if (!series.values || series.values.length === 0) {
    return (
      <EmptyState
        title="No Data Points"
        description={`No samples recorded for '${series.metric_name}' in the selected time window.`}
      />
    );
  }

  const chartData = series.values.map((pt) => ({
    time: new Date(pt.timestamp).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    }),
    rawTimestamp: pt.timestamp,
    value: pt.value,
  }));

  return (
    <div className="rounded-lg border border-border bg-surface p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2.5">
        <div>
          <h3 className="text-xs font-mono font-semibold text-accent">{series.metric_name}</h3>
          <p className="text-[11px] text-text-muted">
            Type: {series.metric_type} &bull; Unit: {series.unit}
            {series.service_name ? ` • Service: ${series.service_name}` : ""}
          </p>
        </div>
        <span className="text-[11px] font-mono text-text-secondary">
          {series.values.length} sample(s)
        </span>
      </div>

      <div className="h-64 w-full" aria-label={`Time series chart for ${series.metric_name}`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#223047" />
            <XAxis
              dataKey="time"
              stroke="#64748b"
              tick={{ fill: "#94a3b8", fontSize: 11 }}
              tickLine={false}
            />
            <YAxis
              stroke="#64748b"
              tick={{ fill: "#94a3b8", fontSize: 11 }}
              tickLine={false}
              unit={series.unit && series.unit !== "1" ? ` ${series.unit}` : ""}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "#182235",
                borderColor: "#223047",
                borderRadius: "6px",
                fontSize: "12px",
                color: "#f8fafc",
              }}
              labelStyle={{ color: "#94a3b8", fontFamily: "monospace" }}
            />
            <Line
              type="monotone"
              dataKey="value"
              name={`${series.metric_name} (${series.unit})`}
              stroke="#6366f1"
              strokeWidth={2}
              dot={{ r: 3, fill: "#6366f1" }}
              activeDot={{ r: 5 }}
              connectNulls={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
