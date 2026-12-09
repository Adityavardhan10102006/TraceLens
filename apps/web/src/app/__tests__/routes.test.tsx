import React from "react";
import "@testing-library/jest-dom/vitest";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import IncidentDetailPage from "@/app/incidents/[incidentId]/page";
import { AppShell } from "@/components/layout/AppShell";

const mockReplace = vi.fn();
let mockPathname = "/dashboard";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace, push: vi.fn() }),
  usePathname: () => mockPathname,
  useParams: () => ({ incidentId: "inc-123" }),
}));

const mockUseApp = vi.fn();
vi.mock("@/components/providers/AppProvider", () => ({
  useApp: () => mockUseApp(),
}));

vi.mock("@/lib/api", () => ({
  api: {
    getIncident: vi.fn().mockResolvedValue({
      data: {
        id: "inc-123",
        workspace_id: "ws-1",
        title: "Database Pool Exhaustion",
        description: "Connections maxed out",
        severity: "critical",
        status: "triggered",
        created_at: "2026-12-09T10:00:00Z",
        events: [
          {
            id: "ev-1",
            incident_id: "inc-123",
            workspace_id: "ws-1",
            event_type: "incident_triggered",
            actor_type: "system",
            payload: {},
            created_at: "2026-12-09T10:00:00Z",
          },
        ],
      },
    }),
    listInvestigations: vi.fn().mockResolvedValue({
      data: [
        {
          id: "inv-1",
          incident_id: "inc-123",
          workspace_id: "ws-1",
          provider: "test",
          model: "deterministic-test",
          status: "completed",
          prompt_version: "v1.0",
          retry_count: 0,
          created_at: "2026-12-09T10:01:00Z",
          redaction_summary: { total_redactions: 2, counts_by_category: { bearer_token: 2 } },
          structured_result: {
            status: "completed",
            executive_summary: "Pool exhaustion caused by slow upstream queries.",
            severity_assessment: "critical",
            hypotheses: [
              {
                hypothesis_id: "H1",
                description: "Long-running transactions held connections",
                supporting_evidence_ids: ["LOG-001"],
                contradicting_evidence_ids: [],
                confidence: 0.92,
                uncertainty_explanation: "Missing DB lock table snapshot",
              },
            ],
            supporting_evidence_ids: ["LOG-001"],
            contradicting_evidence_ids: [],
            impact_assessment: {
              affected_services: ["checkout-api"],
              observed_symptoms: ["504 timeouts"],
              impact_indicators: ["ERROR logs"],
              time_window: "10m",
              known_unknowns: [],
            },
            recommended_actions: [
              {
                action: "Increase pool size and inspect slow queries",
                priority: "high",
                reason: "Mitigate immediate connection starvation",
                supporting_evidence_ids: ["LOG-001"],
                caveats: "Monitor DB CPU",
              },
            ],
            evidence_summary: "1 log analyzed",
            limitations: ["No slow query log attached"],
          },
        },
      ],
    }),
  },
}));

describe("Protected Routes, AppShell, and Incident Investigation View", () => {
  beforeEach(() => {
    mockReplace.mockReset();
    mockPathname = "/dashboard";
  });

  it("redirects unauthenticated users to /login", async () => {
    mockUseApp.mockReturnValue({
      user: null,
      authLoading: false,
      workspaces: [],
      activeWorkspace: null,
      projects: [],
      activeProject: null,
      timeRange: "1h",
      setTimeRange: vi.fn(),
      selectWorkspace: vi.fn(),
      selectProject: vi.fn(),
      logout: vi.fn(),
    });

    render(
      <AppShell>
        <div>Protected Content</div>
      </AppShell>
    );

    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith("/login");
    });
  });

  it("renders IncidentDetailPage with AI Investigation hypotheses, citations, and RBAC controls", async () => {
    mockPathname = "/incidents/inc-123";
    mockUseApp.mockReturnValue({
      user: { id: "u-1", email: "sre@tracelens.local", full_name: "SRE Lead", is_active: true, is_superuser: false, created_at: "" },
      authLoading: false,
      workspaces: [{ id: "ws-1", name: "Core Ops", slug: "core-ops", current_user_role: "engineer", created_at: "" }],
      activeWorkspace: { id: "ws-1", name: "Core Ops", slug: "core-ops", current_user_role: "engineer", created_at: "" },
      projects: [],
      activeProject: null,
      timeRange: "1h",
      canEdit: true,
      canAdmin: false,
      setTimeRange: vi.fn(),
      selectWorkspace: vi.fn(),
      selectProject: vi.fn(),
      logout: vi.fn(),
    });

    render(<IncidentDetailPage />);

    await waitFor(() => {
      expect(screen.getByText("Database Pool Exhaustion")).toBeInTheDocument();
    });

    expect(screen.getByText("Pool exhaustion caused by slow upstream queries.")).toBeInTheDocument();
    expect(screen.getByText("[H1] Long-running transactions held connections")).toBeInTheDocument();
    expect(screen.getByText("+LOG-001")).toBeInTheDocument();
    expect(screen.getByText("92% confidence")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Run AI Investigation/i })).toBeInTheDocument();
  });
});
