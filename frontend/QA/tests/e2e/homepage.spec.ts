
import { test, expect } from "@playwright/test";

test("Site Studio homepage loads successfully", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveTitle(/WebX Studio/i);
  await expect(page.locator("body")).toBeVisible();
});
