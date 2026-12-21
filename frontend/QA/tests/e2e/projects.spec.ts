
import { test, expect } from "@playwright/test";

test("Projects page loads successfully", async ({ page }) => {
  await page.goto("/projects");

  await expect(page.locator("body")).toBeVisible();
  await expect(page).toHaveURL(/\/projects/);
});
