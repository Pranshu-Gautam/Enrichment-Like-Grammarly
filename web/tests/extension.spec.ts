import { chromium, expect, test } from "@playwright/test";
import { resolve } from "node:path";

test("packaged extension loads its worker and refuses unauthenticated capture", async ({}, testInfo) => {
  const extensionPath = resolve("../extension/dist");
  const context = await chromium.launchPersistentContext(testInfo.outputPath("profile"), {
    channel: "chromium", headless: true,
    args: [`--disable-extensions-except=${extensionPath}`, `--load-extension=${extensionPath}`],
  });
  try {
    const worker = context.serviceWorkers()[0] || await context.waitForEvent("serviceworker");
    const id = new URL(worker.url()).host;
    const page = await context.newPage();
    await page.goto(`chrome-extension://${id}/src/popup.html`);
    await expect(page.getByRole("heading", { name: "Team login" })).toBeVisible();
    const response = await page.evaluate(async () => (globalThis as any).chrome.runtime.sendMessage({ type: "CAPTURE_CURRENT" }));
    expect(response.error).toContain("Sign in before capturing");
    const stored = await worker.evaluate(async () => (globalThis as any).chrome.storage.local.get("currentSelection"));
    expect(stored.currentSelection).toBeUndefined();
  } finally { await context.close(); }
});
