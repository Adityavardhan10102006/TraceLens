import { expect, test } from "@playwright/test";

test.describe("TraceLens End-to-End UI Journeys", () => {
  test("redirects unauthenticated root visit to /login and navigates to /register", async ({ page }) => {
    await page.goto("/");
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByRole("heading", { name: "Sign in to TraceLens" })).toBeVisible();
    await page.getByRole("link", { name: "Create one" }).click();
    await expect(page).toHaveURL(/\/register/);
    await expect(page.getByRole("heading", { name: "Create TraceLens Account" })).toBeVisible();
  });

  test("registers a new user, navigates dashboard -> projects -> logs -> traces -> metrics -> alerts -> incidents", async ({
    page,
  }) => {
    const uniqueEmail = `e2e_${Date.now()}@tracelens.local`;
    await page.goto("/register");
    await page.getByLabel("Full Name").fill("Playwright Operator");
    await page.getByLabel("Email Address").fill(uniqueEmail);
    await page.getByLabel("Password").fill("PlaywrightPass123!");
    await page.getByRole("button", { name: "Create Account" }).click();

    await expect(page).toHaveURL(/\/dashboard/);
    await expect(page.getByRole("heading", { name: "Workspace Overview" })).toBeVisible();

    // Navigate to Settings and create a workspace
    await page.getByRole("link", { name: "Settings" }).click();
    await expect(page).toHaveURL(/\/settings/);
    await page.getByLabel("Workspace Name").fill("Playwright WS");
    await page.getByRole("button", { name: "Create", exact: true }).click();
    await expect(page.getByText(/Workspace 'Playwright WS' created/)).toBeVisible();

    // Navigate to Projects and create a project
    await page.getByRole("link", { name: "Projects" }).click();
    await expect(page).toHaveURL(/\/projects/);
    await page.getByRole("button", { name: "New Project" }).click();
    await page.getByLabel("Project Name").fill("PW Service");
    await page.getByRole("button", { name: "Create Project" }).click();
    await expect(page.getByText("PW Service")).toBeVisible();

    // Navigate across telemetry and alerting pages
    await page.getByRole("link", { name: "Logs" }).click();
    await expect(page).toHaveURL(/\/logs/);
    await page.getByRole("link", { name: "Traces" }).click();
    await expect(page).toHaveURL(/\/traces/);
    await page.getByRole("link", { name: "Metrics" }).click();
    await expect(page).toHaveURL(/\/metrics/);
    await page.getByRole("link", { name: "Alerts" }).click();
    await expect(page).toHaveURL(/\/alerts/);

    // Declare an incident and open its detail + AI investigation panel
    await page.getByRole("link", { name: "Incidents" }).click();
    await expect(page).toHaveURL(/\/incidents/);
    await page.getByRole("button", { name: "Declare Incident" }).click();
    await page.getByLabel("Incident Title").fill("PW Latency Spike");
    await page.getByRole("button", { name: "Declare Incident" }).last().click();
    await page.getByRole("link", { name: "PW Latency Spike" }).click();
    await expect(page.getByText("Evidence-Grounded AI Investigation")).toBeVisible();
  });
});
