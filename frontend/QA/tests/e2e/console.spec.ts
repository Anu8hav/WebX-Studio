
import { test, expect } from "@playwright/test";

test("Homepage has no uncaught JavaScript errors", async ({ page }) => {
  const pageErrors: string[] = [];

  page.on("pageerror", (error) => {
    pageErrors.push(error.message);
  });

  await page.goto("/");
  await page.waitForLoadState("networkidle");

  expect(pageErrors).toEqual([]);
});
