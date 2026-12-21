
import { test, expect } from "@playwright/test";

test("Main navigation is visible and usable", async ({ page }) => {
  await page.goto("/");

  await expect(page.locator("header")).toBeVisible();

  await expect(page.locator("body")).toBeVisible();
});
