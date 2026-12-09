import React from "react";
import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import {
  AlertBanner,
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  SeverityBadge,
  StatusBadge,
} from "@/components/ui/primitives";

describe("TraceLens Design System Primitives", () => {
  it("renders SeverityBadge and StatusBadge with paired labels", () => {
    render(
      <div>
        <SeverityBadge severity="critical" />
        <StatusBadge status="acknowledged" />
      </div>
    );
    expect(screen.getByText("critical")).toBeInTheDocument();
    expect(screen.getByText("acknowledged")).toBeInTheDocument();
  });

  it("renders LoadingState, EmptyState, and ErrorState with retry callback", () => {
    const onRetry = vi.fn();
    render(
      <div>
        <LoadingState label="Fetching logs..." />
        <EmptyState title="No Data" description="Nothing recorded." />
        <ErrorState message="Backend offline" onRetry={onRetry} />
      </div>
    );
    expect(screen.getByText("Fetching logs...")).toBeInTheDocument();
    expect(screen.getByText("No Data")).toBeInTheDocument();
    expect(screen.getByText("Backend offline")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("disables Button when loading and fires dismiss on AlertBanner", () => {
    const onDismiss = vi.fn();
    render(
      <div>
        <Button loading>Saving</Button>
        <AlertBanner variant="danger" message="Invalid credentials" onDismiss={onDismiss} />
      </div>
    );
    expect(screen.getByRole("button", { name: /Saving/i })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Dismiss notification" }));
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });
});
