// Run with an installed Playwright module; no application dependency is added.
// PLAYWRIGHT_MODULE=/path/to/playwright/index.mjs node docs/frontend-enhancements/browser-check.mjs
import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || "playwright");
const target = process.env.TARGET_URL || "http://127.0.0.1:3100";
const source = process.env.SOURCE_URL || "http://localhost:5174";
const out = new URL("./", import.meta.url);
await mkdir(new URL("screenshots/", out), { recursive: true });
const browser = await chromium.launch({ channel: "chrome", headless: true });
const results = { target, source, checks: [], errors: [], layouts: [], comparisons: [] };
const check = async (name, action) => {
  try {
    await action();
    results.checks.push({ name, passed: true });
  } catch (error) {
    results.checks.push({ name, passed: false, error: error.message });
  }
};
const ready = async (page) => {
  await page.locator(".welcome-content").waitFor();
  await page.evaluate(() => document.fonts.ready);
};
const capture = async (page, name) => {
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: new URL(`screenshots/${name}.png`, out).pathname, fullPage: true });
};
const layout = async (page, name) => {
  const metrics = await page.evaluate(() => {
    const box = (selector) => {
      const el = document.querySelector(selector);
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return { x: r.x, y: r.y, width: r.width, height: r.height, font: getComputedStyle(el).fontFamily };
    };
    return {
      width: innerWidth, scrollWidth: document.documentElement.scrollWidth,
      header: box(".site-header"), title: box("h1"), theme: document.documentElement.dataset.theme,
    };
  });
  results.layouts.push({ name, ...metrics });
  assert.equal(metrics.scrollWidth, metrics.width, `${name}: horizontal overflow`);
  return metrics;
};
try {
  for (const [viewportName, width, height] of [["desktop", 1920, 1080], ["mobile", 390, 844], ["tablet", 820, 1180]]) {
    for (const theme of ["light", "dark"]) {
      const context = await browser.newContext({ viewport: { width, height }, colorScheme: theme, reducedMotion: "reduce" });
      const page = await context.newPage();
      page.on("pageerror", (error) => results.errors.push({ viewportName, theme, type: "pageerror", message: error.message }));
      page.on("console", (message) => {
        if (["error", "warning"].includes(message.type())) results.errors.push({ viewportName, theme, type: message.type(), message: message.text() });
      });
      await page.goto(target);
      await ready(page);
      const name = `${viewportName}-${theme}`;
      await check(`${name}: initial system theme, layout, reduced motion`, async () => {
        assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
        await layout(page, name);
        assert.equal(await page.locator(".studio-marquee-track").evaluate((el) => getComputedStyle(el).animationName), "none");
        assert.match(await page.locator("h1").evaluate((el) => getComputedStyle(el).fontFamily), /spaceGrotesk/);
      });
      await capture(page, `next-${name}`);
      const reference = await context.newPage();
      await reference.goto(source);
      await ready(reference);
      await capture(reference, `vite-${name}`);
      const sourceMetrics = await layout(reference, `vite-${name}`);
      const nextMetrics = await layout(page, `next-${name}`);
      results.comparisons.push({ name, sourceTitle: sourceMetrics.title, nextTitle: nextMetrics.title });
      await reference.close();
      await check(`${name}: keyboard skip link and visible focus`, async () => {
        await page.keyboard.press("Tab");
        assert.equal(await page.locator(":focus").textContent(), "Skip to main content");
        const focus = await page.locator(":focus").evaluate((el) => getComputedStyle(el).outlineStyle);
        assert.notEqual(focus, "none");
        await page.keyboard.press("Enter");
        assert.equal(await page.locator(":focus").getAttribute("id"), "main-content");
      });
      await check(`${name}: header navigation and auth disclosure`, async () => {
        if (width < 768) {
          await page.getByRole("button", { name: "Open navigation", exact: true }).click();
          assert.equal(await page.locator(":focus").textContent(), "Home");
          await page.keyboard.press("Escape");
          assert.equal(await page.locator(":focus").getAttribute("aria-label"), "Open navigation");
          await page.getByRole("button", { name: "Open navigation", exact: true }).click();
          await capture(page, `next-${name}-menu`);
        }
        await page.getByRole("link", { name: "Documentation", exact: true }).click();
        await page.getByRole("heading", { name: "Documentation", exact: true }).waitFor();
        assert.equal(await page.locator(":focus").getAttribute("id"), "main-content");
        for (const label of ["Templates", "Help & Support", "Home"]) {
          if (width < 768) await page.getByRole("button", { name: "Open navigation", exact: true }).click();
          await page.getByRole("link", { name: label, exact: true }).click();
          if (label === "Home") await ready(page);
          else await page.getByRole("heading", { name: label, exact: true }).waitFor();
        }
        if (width < 768) await page.getByRole("button", { name: "Open navigation", exact: true }).click();
        await page.getByRole("button", { name: "Login", exact: true }).filter({ visible: true }).click();
        await page.getByRole("status").filter({ hasText: "Authentication isn't connected" }).waitFor();
        await page.goto(target);
        await ready(page);
      });
      await check(`${name}: toggle and reload persistence`, async () => {
        const opposite = theme === "dark" ? "light" : "dark";
        await page.getByRole("button", { name: `Switch to ${opposite} mode`, exact: true }).click();
        assert.equal(await page.evaluate(() => localStorage.getItem("site-studio-theme")), opposite);
        await page.reload();
        await ready(page);
        assert.equal(await page.locator("html").getAttribute("data-theme"), opposite);
        await page.getByRole("button", { name: `Switch to ${theme} mode`, exact: true }).click();
      });
      await check(`${name}: project creation, Monaco editing, terminal and preview`, async () => {
        assert.equal(await page.locator(".monaco-editor").count(), 0);
        assert.equal(await page.evaluate(() => performance.getEntriesByType("resource").some((r) => /vs\/(loader|editor)/.test(r.name))), false);
        await page.getByRole("button", { name: "Start a project", exact: true }).click();
        await page.getByRole("button", { name: "Create project", exact: true }).click();
        assert.equal(await page.locator(".workbench-layout").count(), 0);
        await page.getByRole("textbox", { name: "Project name", exact: true }).fill("Harbor Coffee");
        await page.getByRole("textbox", { name: "Project description", exact: true }).fill("A neighborhood coffee shop with menus and opening hours.");
        await page.getByRole("button", { name: "Create project", exact: true }).click();
        await page.locator(".monaco-editor").waitFor({ timeout: 60000 });
        await page.waitForFunction(() => window.monaco?.editor.getModels().length > 0);
        await page.locator(".monaco-editor .view-lines").click();
        await page.keyboard.press("ControlOrMeta+Home");
        await page.keyboard.type("// Verified local edit\n");
        await page.waitForFunction(() => window.monaco.editor.getModels().some((model) => model.getValue().includes("Verified local edit")));
        // Skip navigation must move focus without resetting the active workspace.
        await page.locator(".site-skip-link").focus();
        await page.keyboard.press("Enter");
        assert.equal(await page.locator(".workbench-layout").count(), 1);
        await page.getByRole("button", { name: "Output", exact: true }).click();
        await page.getByText("Build output will appear here when a runtime is connected.").waitFor();
        await page.getByRole("button", { name: "Problems", exact: false }).click();
        await page.getByText("No problems detected in this preview.").waitFor();
        await page.getByRole("button", { name: "Terminal", exact: true }).click();
        await layout(page, `${name}-workspace`);
        await capture(page, `next-${name}-workspace`);
        await page.getByRole("button", { name: "Preview", exact: true }).click();
        await page.getByRole("button", { name: "Mobile", exact: true }).click();
        assert.equal(await page.locator(".mock-site.mobile").count(), 1);
        await layout(page, `${name}-preview`);
        await capture(page, `next-${name}-preview`);
        await page.getByRole("button", { name: "Desktop", exact: true }).click();
        await page.getByRole("button", { name: "Code", exact: true }).click();
        await page.locator(".monaco-editor").waitFor();
        await page.waitForFunction(() => window.monaco?.editor.getModels().some((model) => model.getValue().includes("Verified local edit")));
        assert.equal(await page.getByRole("button", { name: "Publish", exact: true }).isDisabled(), true);
        if (width > 860) {
          await page.getByRole("button", { name: "Collapse sidebar", exact: true }).click();
          assert.equal(await page.locator(".studio-shell.sidebar-collapsed").count(), 1);
          await page.getByRole("button", { name: "Expand sidebar", exact: true }).click();
        }
        await page.getByRole("button", { name: "Projects", exact: true }).first().click();
        await page.getByRole("textbox", { name: "Search projects" }).fill("Harbor");
        assert.equal(await page.locator(".project-card").count(), 1);
        await page.locator(".project-card").click();
        await page.locator(".monaco-editor").waitFor();
      });
      await writeFile(new URL(`accessibility-${name}.txt`, out), await page.locator("body").ariaSnapshot());
      await context.close();
    }
  }
  await check("all four baseline routes return 200 and enhanced shell", async () => {
    const context = await browser.newContext();
    const page = await context.newPage();
    for (const path of ["/", "/projects", "/projects/review-project/plan", "/projects/review-project/workspace"]) {
      const response = await page.goto(`${target}${path}`);
      assert.equal(response.status(), 200, path);
      await ready(page);
      assert.equal(await page.locator(".site-header").count(), 1);
    }
    await context.close();
  });
  for (const mode of ["saved-dark", "invalid-saved", "storage-blocked"]) {
    await check(`${mode}: correct theme before hydration with JS bundles withheld`, async () => {
      const context = await browser.newContext({ colorScheme: "dark" });
      await context.addInitScript((mode) => {
        if (mode === "storage-blocked") {
          Storage.prototype.getItem = () => { throw new Error("Storage blocked"); };
          Storage.prototype.setItem = () => { throw new Error("Storage blocked"); };
        } else localStorage.setItem("site-studio-theme", mode === "saved-dark" ? "dark" : "invalid");
      }, mode);
      await context.route("**/_next/**/*.js", (route) => route.abort());
      const page = await context.newPage();
      await page.goto(target);
      assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
      assert.equal(await page.locator("body").evaluate((el) => getComputedStyle(el).backgroundColor), "rgb(20, 17, 31)");
      await context.close();
    });
  }
  await check("blocked storage: interactive toggle remains usable", async () => {
    const context = await browser.newContext({ colorScheme: "dark" });
    await context.addInitScript(() => {
      Storage.prototype.getItem = () => { throw new Error("Storage blocked"); };
      Storage.prototype.setItem = () => { throw new Error("Storage blocked"); };
    });
    const page = await context.newPage();
    await page.goto(target);
    await ready(page);
    await page.getByRole("button", { name: "Switch to light mode", exact: true }).click();
    assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
    await context.close();
  });
  await check("no console warnings, console errors, page or hydration errors", () => assert.deepEqual(results.errors, []));
} finally {
  await writeFile(new URL("browser-results.json", out), JSON.stringify(results, null, 2) + "\n");
  await browser.close();
}
console.log(JSON.stringify({ passed: results.checks.filter((c) => c.passed).length, failed: results.checks.filter((c) => !c.passed) }, null, 2));
if (results.checks.some((c) => !c.passed)) process.exitCode = 1;
