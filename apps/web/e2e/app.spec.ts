import { expect, test } from "@playwright/test";

test.describe("TraceLens Critical User Journeys", () => {
  test("redirects unauthenticated root visit to /login and renders sign-in form", async ({ page }) => {
    await page.goto("/");
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByRole("heading", { name: "Sign in to TraceLens" })).toBeVisible();
    await expect(page.getByLabel("Email Address")).toBeVisible();
    await expect(page.getByLabel("Password")).toBeVisible();
  });

  test("navigates to /register from /login", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("link", { name: "Create one" }).click();
    await expect(page).toHaveURL(/\/register/);
    await expect(page.getByRole("heading", { name: "Create TraceLens Account" })).toBeVisible();
  });
});
