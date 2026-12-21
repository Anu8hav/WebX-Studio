// Extends browser-check.mjs coverage without replacing its historical artifacts.
// PLAYWRIGHT_MODULE=/path/to/playwright/index.mjs node docs/frontend-enhancements/workspace-check.mjs
import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { execFileSync } from "node:child_process";

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || "playwright");
const target = process.env.TARGET_URL || "http://127.0.0.1:3200";
const out = new URL("../frontend-final-fixes/", import.meta.url);
await mkdir(new URL("screenshots/", out), { recursive: true });
const results = { target, checks: [], errors: [], layouts: [] };
const browser = await chromium.launch({ channel: "chrome", headless: true });
const check = async (name, action) => {
  try { await action(); results.checks.push({ name, passed: true }); }
  catch (error) {
    results.checks.push({ name, passed: false, error: error.stack });
    console.error(name, error.message);
  }
};
const noOverflow = async (page, name) => {
  const metrics = await page.evaluate(() => ({
    width: innerWidth, scrollWidth: document.documentElement.scrollWidth,
    mainWidth: document.querySelector("main").clientWidth,
    mainScrollWidth: document.querySelector("main").scrollWidth,
  }));
  results.layouts.push({ name, ...metrics });
  assert.equal(metrics.scrollWidth, metrics.width, name);
  assert.ok(metrics.mainScrollWidth <= metrics.mainWidth + 1, `${name}: main overflow`);
};
const ready = async (page) => {
  await page.locator(".welcome-content").waitFor();
  await page.evaluate(() => document.fonts.ready);
};
// Events update React first; container queries and CSS need a rendered frame.
const settle = (page) => page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
const openProjects = async (page, width) => {
  if (width <= 860) await page.getByRole("button", { name: "Open menu", exact: true }).click();
  await page.locator(".sidebar").getByRole("button", { name: "Projects", exact: true }).click();
};
const editorReady = async (page) => {
  await page.locator(".monaco-editor").waitFor({ timeout: 60000 });
  await page.waitForFunction(() => window.monaco?.editor.getModels().length);
};
const replaceCode = async (page, text) => {
  await page.locator(".monaco-editor .view-lines").click();
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.insertText(text);
  await page.waitForFunction((text) => window.monaco.editor.getModels().some((model) => model.getValue() === text), text);
};
const capture = async (page, name) => {
  await page.locator(".toast-message").waitFor({ state: "hidden" });
  await settle(page);
  await page.screenshot({ path: new URL(`screenshots/${name}.png`, out).pathname, fullPage: true });
};

try {
  for (const [device, width, height] of [["desktop", 1920, 1080], ["tablet", 820, 1180], ["mobile", 390, 844]]) {
    for (const theme of ["light", "dark"]) {
      const name = `${device}-${theme}`;
      const context = await browser.newContext({ viewport: { width, height }, colorScheme: theme, reducedMotion: "reduce" });
      const page = await context.newPage();
      page.setDefaultTimeout(10000);
      page.on("pageerror", (error) => results.errors.push({ name, type: "pageerror", message: error.message }));
      page.on("console", (message) => {
        if (["warning", "error"].includes(message.type())) results.errors.push({ name, type: message.type(), message: message.text() });
      });
      await page.goto(target);
      await ready(page);
      await check(`${name}: theme, skip link, focus and independent content scroll`, async () => {
        assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
        await noOverflow(page, name);
        await page.keyboard.press("Tab");
        assert.equal(await page.locator(":focus").textContent(), "Skip to main content");
        assert.notEqual(await page.locator(":focus").evaluate((el) => getComputedStyle(el).outlineStyle), "none");
        await page.keyboard.press("Enter");
        assert.equal(await page.locator(":focus").getAttribute("id"), "main-content");
        const y = await page.locator(".sidebar").evaluate((el) => el.getBoundingClientRect().y);
        await page.locator("main").evaluate((el) => { el.scrollTop = 160; });
        assert.equal(await page.evaluate(() => scrollY), 0);
        assert.equal(await page.locator(".sidebar").evaluate((el) => el.getBoundingClientRect().y), y);
        await page.locator("main").evaluate((el) => { el.scrollTop = 0; });
      });
      await check(`${name}: sidebar toggle and mobile focus containment`, async () => {
        if (width > 860) {
          await page.getByRole("button", { name: "Collapse sidebar", exact: true }).click();
          assert.equal(await page.getByRole("button", { name: "Expand sidebar", exact: true }).getAttribute("aria-expanded"), "false");
          await page.getByRole("button", { name: "Expand sidebar", exact: true }).click();
        } else {
          assert.equal(await page.locator(".sidebar").isVisible(), false);
          await page.getByRole("button", { name: "Open menu", exact: true }).click();
          assert.equal(await page.locator(":focus").getAttribute("aria-label"), "Close menu");
          await page.keyboard.press("Shift+Tab");
          assert.equal(await page.locator(":focus").getAttribute("aria-label"), "Settings");
          await page.keyboard.press("Tab");
          assert.equal(await page.locator(":focus").getAttribute("aria-label"), "Close menu");
          await page.keyboard.press("Escape");
          await page.waitForFunction(() => document.activeElement?.getAttribute("aria-label") === "Open menu");
          await page.getByRole("button", { name: "Open menu", exact: true }).click();
          await page.locator(".sidebar-mobile-overlay").click({ position: { x: width - 8, y: 100 } });
          assert.equal(await page.locator(".sidebar").isVisible(), false);
          await page.getByRole("button", { name: "Open menu", exact: true }).click();
          await page.getByRole("button", { name: "Close menu", exact: true }).click();
        }
      });
      await openProjects(page, width);
      await page.locator(".project-card").first().click();
      await editorReady(page);
      const editedPage = "// Verified workspace edit\nexport default function Page() { return null; }";
      const editedCss = "body { margin: 4px; } /* Verified CSS edit */";
      await check(`${name}: Files hidden by default, keyboard folder and multi-file retention`, async () => {
        assert.equal(await page.locator("#project-files").isVisible(), false);
        assert.equal(await page.getByRole("button", { name: "Draft", exact: true }).count(), 0);
        await replaceCode(page, editedPage);
        await page.getByRole("button", { name: "Show files panel", exact: true }).click();
        await page.getByRole("button", { name: "globals.css", exact: true }).click();
        await editorReady(page);
        await replaceCode(page, editedCss);
        await page.getByRole("button", { name: "Hide files panel", exact: true }).click();
        await page.getByRole("button", { name: "Show files panel", exact: true }).click();
        assert.equal((await page.locator(".editor-tab").textContent()).trim(), "globals.css");
        const folder = page.locator("summary").filter({ hasText: "(marketing)" });
        await folder.focus();
        await page.keyboard.press("Enter");
        assert.equal(await folder.locator("..").getAttribute("open"), null);
        await page.keyboard.press("Enter");
        await page.getByRole("button", { name: "page.tsx", exact: true }).click();
        await page.waitForFunction(() => document.querySelector(".monaco-editor").textContent.replaceAll("\u00a0", " ").includes("Verified workspace edit"));
        await page.getByRole("button", { name: "Hide files panel", exact: true }).click();
        await noOverflow(page, `${name}-workspace`);
        await capture(page, `${name}-workspace`);
      });
      await check(`${name}: archive interoperability and all edited available files`, async () => {
        const [download] = await Promise.all([
          page.waitForEvent("download"),
          page.getByRole("button", { name: "Download project ZIP", exact: true }).click(),
        ]);
        const path = await download.path();
        assert.match(download.suggestedFilename(), /\.zip$/);
        // Python's independent ZIP reader verifies CRCs and exact nested contents.
        const archive = JSON.parse(execFileSync("python3", ["-c",
          "import zipfile,json,sys\nwith zipfile.ZipFile(sys.argv[1]) as z:\n assert z.testzip() is None\n print(json.dumps({n:z.read(n).decode('utf-8') for n in z.namelist()}))",
          path], { encoding: "utf8" }));
        assert.equal(Object.keys(archive).length, 10);
        const root = Object.keys(archive)[0].split("/")[0];
        assert.equal(archive[`${root}/app/(marketing)/page.tsx`], editedPage);
        assert.equal(archive[`${root}/app/globals.css`], editedCss);
        assert.match(archive[`${root}/README.md`], /not a complete runnable app/);
        assert.ok(!Object.keys(archive).some((path) => /\/(?:\.env|node_modules|\.next|dist)\//.test(path)));
        const manifest = JSON.parse(archive[`${root}/project.json`]);
        assert.equal(manifest.source, "site-studio-preview-export");
      });
      await check(`${name}: project-scoped edits survive leaving and reopening`, async () => {
        await page.locator(".breadcrumbs").getByRole("button", { name: "Projects", exact: true }).click();
        await page.locator(".project-card").nth(1).click();
        await editorReady(page);
        assert.equal(await page.locator(".monaco-editor .view-lines").evaluate((el) => el.textContent.includes("Verified")), false);
        await page.locator(".breadcrumbs").getByRole("button", { name: "Projects", exact: true }).click();
        await page.locator(".project-card").first().click();
        await editorReady(page);
        await page.waitForFunction(() => document.querySelector(".monaco-editor").textContent.replaceAll("\u00a0", " ").includes("Verified workspace edit"));
      });
      await check(`${name}: responsive sample, device width, maximization and editor return`, async () => {
        await page.getByRole("button", { name: "Open preview", exact: true }).click();
        await page.getByRole("button", { name: "Maximize preview", exact: true }).click();
        await settle(page);
        const desktopWidth = await page.locator(".preview-frame").evaluate((el) => el.clientWidth);
        await page.getByRole("button", { name: "Mobile preview", exact: true }).click();
        await page.locator(".preview-frame.mobile").waitFor();
        await settle(page);
        const mobileWidth = await page.locator(".preview-frame").evaluate((el) => el.clientWidth);
        assert.ok(mobileWidth <= 420);
        if (desktopWidth > 420) assert.ok(mobileWidth < desktopWidth);
        assert.equal(await page.locator(".mock-hero").evaluate((el) => getComputedStyle(el).gridTemplateColumns.split(" ").length), 1);
        assert.equal(await page.locator(".mock-site").evaluate((el) => el.scrollWidth <= el.clientWidth), true);
        await noOverflow(page, `${name}-preview`);
        await capture(page, `${name}-preview`);
        await page.getByRole("button", { name: "Desktop preview", exact: true }).click();
        await page.locator(".preview-frame.desktop").waitFor();
        await settle(page);
        if (width === 1920) assert.equal(await page.locator(".mock-hero").evaluate((el) => getComputedStyle(el).gridTemplateColumns.split(" ").length), 2);
        await page.getByRole("button", { name: "Exit maximized preview", exact: true }).click();
        await page.getByRole("button", { name: "Back to code workspace", exact: true }).click();
        await editorReady(page);
        await page.waitForFunction(() => document.querySelector(".monaco-editor").textContent.replaceAll("\u00a0", " ").includes("Verified workspace edit"));
      });
      await check(`${name}: font controls to 200%, focus, preview isolation and persisted preference`, async () => {
        if (await page.locator(".workbench-layout").count()) await page.getByRole("button", { name: "Open preview", exact: true }).click();
        const font = await page.locator(".mock-lead").evaluate((el) => getComputedStyle(el).fontSize);
        await page.getByRole("button", { name: "Accessibility settings", exact: true }).click();
        assert.equal(await page.locator(":focus").getAttribute("aria-label"), "Decrease font size");
        for (let i = 0; i < 4; i++) {
          await page.getByRole("button", { name: "Increase font size", exact: true }).click();
          await settle(page);
          await noOverflow(page, `${name}-${[110, 125, 150, 200][i]}-preview`);
        }
        await settle(page);
        assert.equal(await page.locator("html").getAttribute("data-font-scale"), "200");
        assert.equal(await page.locator("html").evaluate((el) => getComputedStyle(el).fontSize), "32px");
        assert.equal(await page.locator(".mock-lead").evaluate((el) => getComputedStyle(el).fontSize), font);
        assert.equal(await page.getByRole("button", { name: "Increase font size", exact: true }).isDisabled(), true);
        await page.keyboard.press("Escape");
        assert.equal(await page.locator(":focus").getAttribute("aria-label"), "Accessibility settings");
        await noOverflow(page, `${name}-200-preview`);
        await page.getByRole("button", { name: "Back to code workspace", exact: true }).click();
        await editorReady(page);
        await noOverflow(page, `${name}-200-workspace`);
        assert.equal(await page.locator(".toolbar-button").first().evaluate((el) => getComputedStyle(el).fontSize), "26px");
        await page.getByRole("button", { name: "Show files panel", exact: true }).click();
        await noOverflow(page, `${name}-200-files`);
        await page.getByRole("button", { name: "Hide files panel", exact: true }).click();
        // A short viewport forces real sidebar overflow; scrolling it must not move main.
        await page.setViewportSize({ width, height: 240 });
        await settle(page);
        if (width <= 860) await page.getByRole("button", { name: "Open menu", exact: true }).click();
        const scrolled = await page.locator(".sidebar").evaluate((el) => { el.scrollTop = 100; return el.scrollTop; });
        assert.ok(scrolled > 0, "sidebar must scroll independently");
        assert.equal(await page.locator("main").evaluate((el) => el.scrollTop), 0);
        if (width <= 860) await page.keyboard.press("Escape");
        await page.setViewportSize({ width, height });
        await capture(page, `${name}-200-workspace`);
        await writeFile(new URL(`accessibility-${name}.txt`, out), await page.locator("body").ariaSnapshot());
        await page.reload();
        await ready(page);
        assert.equal(await page.locator("html").getAttribute("data-font-scale"), "200");
        assert.equal(await page.evaluate(() => localStorage.getItem("site-studio-font-scale")), "200");
        await noOverflow(page, `${name}-200-home`);
        await page.getByRole("button", { name: "Open navigation", exact: true }).click();
        assert.equal(await page.locator(":focus").textContent(), "Home");
        await page.keyboard.press("Escape");
        assert.equal(await page.locator(":focus").getAttribute("aria-label"), "Open navigation");
        await openProjects(page, width);
        await page.locator(".project-card").first().click();
        await editorReady(page);
        await page.getByRole("button", { name: "Accessibility settings", exact: true }).click();
        await page.getByRole("button", { name: "Reset font size to default", exact: true }).click();
        await settle(page);
        assert.equal(await page.locator("html").getAttribute("data-font-scale"), "100");
        await page.getByRole("button", { name: "Increase font size", exact: true }).focus();
        await page.keyboard.press("Enter");
        await settle(page);
        assert.equal(await page.locator("html").getAttribute("data-font-scale"), "110");
        await page.getByRole("button", { name: "Reset font size to default", exact: true }).click();
        await page.getByRole("button", { name: "Decrease font size", exact: true }).click();
        await page.getByRole("button", { name: "Decrease font size", exact: true }).click();
        await settle(page);
        assert.equal(await page.locator("html").getAttribute("data-font-scale"), "85");
        assert.equal(await page.getByRole("button", { name: "Decrease font size", exact: true }).isDisabled(), true);
        await page.getByRole("button", { name: "Reset font size to default", exact: true }).click();
        await page.getByRole("button", { name: "Close accessibility settings", exact: true }).click();
      });
      await context.close();
    }
  }
  await check("all four preserved routes return 200", async () => {
    const page = await browser.newPage();
    for (const path of ["/", "/projects", "/projects/review/plan", "/projects/review/workspace"]) {
      assert.equal((await page.goto(target + path)).status(), 200);
      await ready(page);
    }
    await page.close();
  });
  for (const mode of ["invalid", "blocked", "saved"]) {
    await check(`${mode}: font preference initialization and blocked-storage controls`, async () => {
      const context = await browser.newContext();
      await context.addInitScript((mode) => {
        if (mode === "blocked") {
          Storage.prototype.getItem = () => { throw new Error("Storage blocked"); };
          Storage.prototype.setItem = () => { throw new Error("Storage blocked"); };
        } else localStorage.setItem("site-studio-font-scale", mode === "saved" ? "200" : "999");
      }, mode);
      const page = await context.newPage();
      await page.goto(target);
      await ready(page);
      assert.equal(await page.locator("html").getAttribute("data-font-scale"), mode === "saved" ? "200" : "100");
      await openProjects(page, 1280);
      await page.locator(".project-card").first().click();
      await page.getByRole("button", { name: "Accessibility settings", exact: true }).click();
      await page.getByRole("button", { name: "Decrease font size", exact: true }).click();
      assert.equal(await page.locator("html").getAttribute("data-font-scale"), mode === "saved" ? "150" : "90");
      await context.close();
    });
  }
  await check("saved 200% is applied before hydration", async () => {
    const context = await browser.newContext();
    await context.addInitScript(() => localStorage.setItem("site-studio-font-scale", "200"));
    await context.route("**/_next/**/*.js", (route) => route.abort());
    const page = await context.newPage();
    await page.goto(target);
    assert.equal(await page.locator("html").getAttribute("data-font-scale"), "200");
    assert.equal(await page.locator("html").evaluate((el) => getComputedStyle(el).fontSize), "32px");
    await noOverflow(page, "pre-hydration-200-home");
    await context.close();
  });
  await check("zero console warnings, errors, uncaught or hydration errors", () => assert.deepEqual(results.errors, []));
} finally {
  await writeFile(new URL("browser-results.json", out), JSON.stringify(results, null, 2) + "\n");
  await browser.close();
}
const failed = results.checks.filter((check) => !check.passed);
console.log(JSON.stringify({ passed: results.checks.length - failed.length, failed }, null, 2));
if (failed.length) process.exitCode = 1;
