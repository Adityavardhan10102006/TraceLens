"use client";

import { useEffect, useState } from "react";
import { api, SystemHealth } from "@/lib/api";

export default function HomePage() {
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function checkHealth() {
      try {
        setLoading(true);
        setError(null);
        const data = await api.getReadiness();
        setHealth(data);
      } catch (err: unknown) {
        if (err instanceof Error) {
          setError(err.message);
        } else {
          setError("Failed to connect to TraceLens API");
        }
      } finally {
        setLoading(false);
      }
    }
    checkHealth();
  }, []);

  return (
    <div className="flex-1 flex flex-col justify-between p-6 sm:p-12 max-w-5xl mx-auto w-full">
      {/* Header */}
      <header className="border-b border-border pb-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded bg-accent flex items-center justify-center font-mono font-bold text-white text-lg">
              TL
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-text-primary">
              TraceLens
            </h1>
          </div>
          <p className="text-sm text-text-secondary mt-1">
            Self-hosted observability with AI-assisted incident investigation
          </p>
        </div>

        <div className="flex items-center gap-2 font-mono text-xs px-3 py-1.5 rounded border border-border bg-surface">
          <span className="text-text-muted">Phase:</span>
          <span className="text-accent font-semibold">01 Foundation</span>
        </div>
      </header>

      {/* Main Status Panel */}
      <section className="my-10 space-y-6">
        <div className="rounded-lg border border-border bg-surface p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-text-primary">
              Backend Service Probe
            </h2>
            <div className="flex items-center gap-2">
              {loading ? (
                <span className="inline-flex items-center gap-1.5 text-xs text-text-muted font-mono">
                  <span className="w-2 h-2 rounded-full bg-warning animate-pulse" />
                  Connecting...
                </span>
              ) : error ? (
                <span className="inline-flex items-center gap-1.5 text-xs text-danger font-mono font-medium">
                  <span className="w-2 h-2 rounded-full bg-danger" />
                  Offline
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-xs text-success font-mono font-medium">
                  <span className="w-2 h-2 rounded-full bg-success" />
                  Online
                </span>
              )}
            </div>
          </div>

          {loading ? (
            <div className="py-6 text-center text-text-muted text-sm font-mono">
              Probing API health endpoints at {process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}...
            </div>
          ) : error ? (
            <div className="rounded border border-danger/30 bg-danger/10 p-4 text-xs font-mono text-danger">
              <p className="font-semibold mb-1">API Connection Warning:</p>
              <p>{error}</p>
              <p className="mt-2 text-text-secondary">
                Ensure the FastAPI backend is running via{" "}
                <code className="text-text-primary bg-surface-raised px-1 py-0.5 rounded">
                  uvicorn app.main:app
                </code>
              </p>
            </div>
          ) : (
            <div className="space-y-4 font-mono text-xs">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                <div className="p-3 rounded bg-surface-raised border border-border/50">
                  <span className="text-text-muted block mb-1">Status</span>
                  <span className="text-success font-bold uppercase">
                    {health?.status}
                  </span>
                </div>
                <div className="p-3 rounded bg-surface-raised border border-border/50">
                  <span className="text-text-muted block mb-1">Version</span>
                  <span className="text-text-primary">{health?.version}</span>
                </div>
                <div className="p-3 rounded bg-surface-raised border border-border/50">
                  <span className="text-text-muted block mb-1">Environment</span>
                  <span className="text-text-primary uppercase">
                    {health?.environment}
                  </span>
                </div>
                <div className="p-3 rounded bg-surface-raised border border-border/50">
                  <span className="text-text-muted block mb-1">Probe Time</span>
                  <span className="text-text-secondary truncate block">
                    {health?.timestamp ? new Date(health.timestamp).toLocaleTimeString() : "-"}
                  </span>
                </div>
              </div>

              {health?.components && (
                <div className="mt-4 border-t border-border pt-4">
                  <h3 className="text-xs text-text-muted uppercase font-semibold mb-3">
                    Configured Infrastructure Components
                  </h3>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {Object.entries(health.components).map(([name, comp]) => (
                      <div
                        key={name}
                        className="flex items-center justify-between p-2.5 rounded bg-surface-raised border border-border/30"
                      >
                        <span className="capitalize text-text-primary font-medium">
                          {name}
                        </span>
                        <div className="flex items-center gap-2">
                          <span className="text-text-muted text-[11px]">
                            {comp.message}
                          </span>
                          <span
                            className={`w-2 h-2 rounded-full ${
                              comp.status === "healthy"
                                ? "bg-success"
                                : comp.status === "degraded"
                                ? "bg-warning"
                                : "bg-danger"
                            }`}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Phase 01 Architecture Checklist */}
        <div className="rounded-lg border border-border bg-surface p-6">
          <h2 className="text-base font-semibold text-text-primary mb-3">
            Core Application Foundation
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs text-text-secondary font-mono">
            <div className="flex items-center gap-2">
              <span className="text-success font-bold">✓</span>
              <span>FastAPI Application Lifespan</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-success font-bold">✓</span>
              <span>Centralized Pydantic v2 Settings</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-success font-bold">✓</span>
              <span>Structured Logging & Redaction</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-success font-bold">✓</span>
              <span>Standard RFC-Style Error Envelope</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-success font-bold">✓</span>
              <span>Liveness (/healthz) & Readiness (/readyz)</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-success font-bold">✓</span>
              <span>Design System Semantic Tokens</span>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-border pt-4 text-xs text-text-muted flex flex-col sm:flex-row items-center justify-between gap-2">
        <span>TraceLens v0.1.0 — Phase 01 Baseline</span>
        <span className="font-mono">Ready for Phase 02 (Persistence & Auth)</span>
      </footer>
    </div>
  );
}
