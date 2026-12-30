import { expect, Page, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

type Mode = "demo" | "live" | "unknown";

function detail(mode: Mode) {
  return {
    id: "lookup-1", source_mode: mode, selected_text: "John Smith", page_title: "Acme",
    quick_status: "completed", deep_status: "not_started", hubspot_status: "not_started",
    quick_brief_json: {
      summary: "A prospect brief.", person: { full_name: "John Smith", company: "Acme" },
      contact_summary: { verified: 0, unverified: 1, demo: mode === "demo" ? 1 : 0 },
    },
    deep_dossier_json: {},
    contacts: [{ id: "contact-1", kind: "email", value: "sample@acme.test", provider: mode === "demo" ? "synthetic" : "perplexity", confidence_tier: mode === "demo" ? "demo" : "unverified" }],
    candidates: [], sources: [], findings: [], crm_exports: [],
  };
}

async function mockApi(page: Page, mode: Mode, options: { ready?: boolean; empty?: boolean; dossier?: boolean } = {}) {
  const record = detail(mode);
  if (options.dossier) Object.assign(record, { findings: [{ id: "finding-1", title: "Leadership appointment", detail: "Alex leads the team.", category: "role", evidence_status: "source_matched", evidence: [{ source_url: "https://acme.test/news", quote: "Alex was appointed to lead the team." }] }], deep_dossier_json: { headline: "A fuller dossier", source_mode: mode, career_timeline: ["Current role at Acme"], likely_priorities: ["A hypothesis about growth"], pain_points: ["Needs further research"], relationship_signals: ["No relationship established"], recommended_outreach: [] } });
  const calls: string[] = [];
  await page.route("**/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    const headers = { "access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "*" };
    if (method === "OPTIONS") return route.fulfill({ status: 204, headers });
    calls.push(`${method} ${path}`);
    let response: unknown;
    if (path === "/v1/settings/integrations") response = { research_mode: mode, research_ready: options.ready ?? true, hubspot_mode: mode === "demo" ? "demo" : "live", perplexity: mode === "live", hubspot: true, queue_mode: "inline" };
    else if (path === "/v1/lookups/resolve") response = { lookup_id: record.id, source_mode: mode, auto_selected: !options.empty, candidates: options.empty ? [] : [{ id: "candidate-1", full_name: "John Smith", confidence: 0.9, provider: mode === "demo" ? "synthetic" : "perplexity" }], selected_candidate: options.empty ? null : { id: "candidate-1" } };
    else if (path.endsWith("/hubspot-sync")) { record.hubspot_status = "demo"; response = { lookup_status: "demo" }; }
    else if (path.endsWith("/hubspot-preview")) response = { properties: { firstname: "John", company: "Acme" }, notes: { summary: "A prospect brief." }, requires_contact_id: false };
    else if (path === "/v1/lookups" && method === "GET") response = [record];
    else if (path === "/v1/lookups" || path === "/v1/lookups/lookup-1") response = record;
    else throw new Error(`Unexpected API request: ${method} ${path}`);
    await route.fulfill({ json: response, headers });
  });
  await page.addInitScript(() => localStorage.setItem("prospect_lookup_token", "test-token"));
  return calls;
}

test("console labels saved demo data and preserves CRM preview status", async ({ page }) => {
  await mockApi(page, "demo");
  await page.goto("/lookups/lookup-1");
  await expect(page.getByText(/Demo data — synthetic examples/).first()).toBeVisible();
  await expect(page.getByText("Demo contacts", { exact: true })).toBeVisible();
  await expect(page.getByText("Verified", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Preview HubSpot export" }).click();
  await expect(page.getByText("demo / preview", { exact: true })).toBeVisible();
});

test("console explains live research is not independently verified", async ({ page }) => {
  await mockApi(page, "live");
  await page.goto("/lookups/lookup-1");
  await expect(page.getByText(/Live research — provider output has not been independently verified/).first()).toBeVisible();
  await expect(page.getByText("Unverified", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Sync to HubSpot" })).toBeEnabled();
});

test("console blocks sync for unknown saved mode", async ({ page }) => {
  await mockApi(page, "unknown");
  await page.goto("/lookups/lookup-1");
  await expect(page.getByText(/Research mode unknown/).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Sync to HubSpot" })).toBeDisabled();
});

test("console reports unconfigured live research", async ({ page }) => {
  await mockApi(page, "live", { ready: false });
  await page.goto("/lookups");
  await expect(page.getByText("Live research unavailable — the research provider is not configured.")).toBeVisible();
});

test("empty live matches are shown without starting synthetic enrichment", async ({ page }) => {
  const calls = await mockApi(page, "live", { empty: true });
  await page.goto("/lookups");
  await page.getByRole("button", { name: "Look up example name" }).click();
  await expect(page.getByText("No matching prospect found. No synthetic match was substituted.")).toBeVisible();
  expect(calls).not.toContain("POST /v1/lookups");
});

async function openPopup(page: Page) {
  // Exercise the real compiled popup. Only browser APIs are stubbed here;
  // loading it as a packaged Chrome extension remains a separate manual check.
  await page.addInitScript(() => {
    const stored: Record<string, unknown> = {
      token: "test-token", apiBaseUrl: "http://127.0.0.1:8000",
      currentSelection: { selectedText: "John Smith", pageUrl: "https://www.linkedin.com/in/john-smith", pageTitle: "Acme", contextSnippet: "John Smith at Acme", capturedAt: Date.now() },
    };
    Object.defineProperty(window, "chrome", { configurable: true, value: {
      storage: { local: {
        get: async (keys: string[]) => Object.fromEntries(keys.map((key) => [key, stored[key]])),
        set: async (values: Record<string, unknown>) => Object.assign(stored, values),
        remove: async (keys: string[]) => keys.forEach((key) => delete stored[key]),
      } },
    } });
  });
  await page.route("**/popup-test.html", async (route) => route.fulfill({ contentType: "text/html", body: await readFile(resolve("../extension/dist/src/popup.html"), "utf8") }));
  await page.route("**/assets/*", async (route) => {
    const filename = new URL(route.request().url()).pathname.split("/").pop()!;
    await route.fulfill({ contentType: filename.endsWith(".css") ? "text/css" : "text/javascript", body: await readFile(resolve("../extension/dist/assets", filename)) });
  });
  await page.setViewportSize({ width: 400, height: 900 });
  await page.goto("/popup-test.html");
}

test("compiled popup displays demo labels and actual CRM preview status", async ({ page }) => {
  await mockApi(page, "demo");
  await openPopup(page);
  await expect(page.getByText(/Demo data — synthetic examples/).first()).toBeVisible();
  await page.getByRole("button", { name: "Resolve prospect" }).click();
  await page.getByRole("button", { name: "Preview HubSpot export" }).click();
  await expect(page.getByText("demo preview — nothing sent", { exact: true })).toBeVisible();
  await expect(page.getByText("verified", { exact: true })).toHaveCount(0);
});

test("compiled popup handles empty live candidate results", async ({ page }) => {
  const calls = await mockApi(page, "live", { empty: true });
  await openPopup(page);
  await page.getByRole("button", { name: "Resolve prospect" }).click();
  await expect(page.getByText("No matching prospect found. Try a more specific name or page.")).toBeVisible();
  expect(calls).not.toContain("POST /v1/lookups");
});

test("manual prospect form opens a researched brief", async ({ page }) => {
  await mockApi(page, "demo");
  await page.goto("/lookups");
  await page.getByLabel("Full name", { exact: true }).fill("John Smith");
  await page.getByLabel("Profile or company page", { exact: true }).fill("https://www.linkedin.com/in/john-smith");
  await page.getByRole("button", { name: "Build prospect brief →" }).click();
  await expect(page).toHaveURL(/lookups\/lookup-1/);
});

test("dossier exposes all sections and inspectable claim evidence", async ({ page }) => {
  await mockApi(page, "live", { dossier: true });
  await page.goto("/lookups/lookup-1");
  await expect(page.getByText("Current role at Acme")).toBeVisible();
  await expect(page.getByText("A hypothesis about growth")).toBeVisible();
  await page.getByText("Inspect evidence (1)").click();
  await expect(page.getByText("“Alex was appointed to lead the team.”")).toBeVisible();
  await page.getByRole("button", { name: "Create starter draft" }).click();
  await expect(page.getByLabel("Outreach draft")).toHaveValue(/Hi John/);
});

test("popup manifest requests persistent site access only as optional permissions", async () => {
  const manifest = JSON.parse(await readFile(resolve("../extension/dist/manifest.json"), "utf8"));
  expect(manifest.side_panel.default_path).toBe("src/popup.html");
  expect(manifest.host_permissions).not.toContain("https://*/*");
  expect(manifest.content_scripts).toBeUndefined();
  expect(manifest.permissions).toContain("sidePanel");
});

test("live CRM handoff requires reviewing fields before any write", async ({ page }) => {
  const calls = await mockApi(page, "live");
  await page.goto("/lookups/lookup-1");
  await page.getByRole("button", { name: "Sync to HubSpot" }).click();
  await expect(page.getByText("Review the CRM handoff")).toBeVisible();
  expect(calls).not.toContain("POST /v1/lookups/lookup-1/hubspot-sync");
  await page.getByRole("button", { name: "Confirm HubSpot export" }).click();
  await expect(page.getByText("demo / preview", { exact: true })).toBeVisible();
});

test("panel live export also requires an explicit confirmation", async ({ page }) => {
  const calls = await mockApi(page, "live");
  await openPopup(page);
  await page.getByRole("button", { name: "Resolve prospect" }).click();
  await page.getByRole("button", { name: "Review HubSpot export" }).click();
  await expect(page.getByText("Review CRM fields")).toBeVisible();
  expect(calls).not.toContain("POST /v1/lookups/lookup-1/hubspot-sync");
  await page.getByRole("button", { name: "Confirm HubSpot export" }).click();
  await expect(page.getByText("demo preview — nothing sent", { exact: true })).toBeVisible();
});
