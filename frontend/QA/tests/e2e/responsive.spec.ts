
import { test, expect } from "@playwright/test";

const screenSizes = [
  { name: "Mobile", width: 375, height: 812 },
  { name: "Large Mobile", width: 430, height: 932 },
  { name: "Tablet", width: 768, height: 1024 },
  { name: "Laptop", width: 1366, height: 768 },
  { name: "Desktop", width: 1920, height: 1080 },
];

for (const screen of screenSizes) {
  test(`Homepage layout check - ${screen.name}`, async ({ page }) => {
    await page.setViewportSize({
      width: screen.width,
      height: screen.height,
    });

    await page.goto("/");

    const pageWidth = await page.evaluate(
      () => document.documentElement.scrollWidth
    );

    expect(
      pageWidth,
      `Horizontal overflow detected on ${screen.name}`
    ).toBeLessThanOrEqual(screen.width);
  });
}
