const DEFAULT_API = "http://127.0.0.1:8000";
const MAX_AGE = 5 * 60 * 1000;

async function policy(url) {
  const { token, apiBaseUrl } = await chrome.storage.local.get(["token", "apiBaseUrl"]);
  if (!token) throw new Error("Sign in before capturing a prospect.");
  const parsed = new URL(url);
  if (!["http:", "https:"].includes(parsed.protocol)) throw new Error("This page does not support prospect lookup.");
  const response = await fetch(`${(apiBaseUrl || DEFAULT_API).replace(/\/$/, "")}/v1/settings/workspace`, { headers: { Authorization: `Bearer ${token}` } });
  if (!response.ok) throw new Error("Could not load workspace site rules. Sign in again or check the API connection.");
  const settings = await response.json();
  const host = parsed.hostname.toLowerCase();
  const allowed = settings.allowed_host_patterns.some(rule => {
    const normalized = rule.toLowerCase().replace(/^\*\./, "");
    return host === normalized || host.endsWith(`.${normalized}`);
  });
  if (!allowed) throw new Error("This site is not enabled. Add its hostname in workspace Settings.");
  return true;
}

async function saveSelection(selection, tab) {
  await policy(tab.url);
  if (!selection || selection.pageUrl !== tab.url || selection.selectedText.length < 2 || selection.selectedText.length > 160) throw new Error("Select a person's name on this page first.");
  const value = { ...selection, tabId: tab.id, contextSnippet: (selection.contextSnippet || "").slice(0, 320), capturedAt: Date.now() };
  await chrome.storage.local.set({ [`selection:${tab.id}`]: value, currentSelection: value });
  return value;
}

async function captureCurrent(tab) {
  await policy(tab.url);
  await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
  const result = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: () => globalThis.__prospectReadSelection?.() || null });
  return saveSelection(result[0]?.result, tab);
}

chrome.runtime.onInstalled.addListener(async () => {
  const stored = await chrome.storage.local.get(["apiBaseUrl"]);
  if (!stored.apiBaseUrl) await chrome.storage.local.set({ apiBaseUrl: DEFAULT_API });
  await chrome.contextMenus.removeAll();
  chrome.contextMenus.create({ id: "research-selection", title: "Research selected prospect", contexts: ["selection"] });
});
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId !== "research-selection" || !tab?.id) return;
  void chrome.sidePanel.open({ tabId: tab.id });
  void captureCurrent(tab).catch(error => chrome.storage.local.set({ captureError: error.message }));
});
chrome.commands.onCommand.addListener((command) => {
  if (command !== "open-research") return;
  void chrome.tabs.query({ active: true, currentWindow: true }).then(([tab]) => {
    if (!tab?.id) return;
    void chrome.sidePanel.open({ tabId: tab.id });
    return captureCurrent(tab);
  }).catch(error => chrome.storage.local.set({ captureError: error.message }));
});
chrome.tabs.onUpdated.addListener((tabId, change) => {
  if (change.url) void chrome.storage.local.remove([`selection:${tabId}`, `lookup:${tabId}`, "currentSelection", "captureError"]);
});
chrome.tabs.onRemoved.addListener(tabId => void chrome.storage.local.remove([`selection:${tabId}`, `lookup:${tabId}`]));
chrome.tabs.onActivated.addListener(async ({ tabId }) => {
  const tab = await chrome.tabs.get(tabId);
  const stored = await chrome.storage.local.get([`selection:${tabId}`]);
  const selection = stored[`selection:${tabId}`];
  if (selection?.pageUrl === tab.url && Date.now() - selection.capturedAt < MAX_AGE) await chrome.storage.local.set({ currentSelection: selection });
  else await chrome.storage.local.remove(["currentSelection"]);
});

chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (sender.id !== chrome.runtime.id) return;
  if (message.type === "OPEN_SELECTION" && sender.tab?.id) void chrome.sidePanel.open({ tabId: sender.tab.id });
  (async () => {
    if (message.type === "OPEN_SELECTION" || message.type === "STORE_SELECTION") return saveSelection(message.selection, sender.tab);
    if (message.type === "POLICY") { await policy(sender.tab.url); return true; }
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id) throw new Error("No active page is available.");
    if (message.type === "CAPTURE_CURRENT") return captureCurrent(tab);
    if (message.type === "CURRENT_CONTEXT") {
      const stored = await chrome.storage.local.get([`selection:${tab.id}`, `lookup:${tab.id}`]);
      const selection = stored[`selection:${tab.id}`];
      const valid = selection?.pageUrl === tab.url && Date.now() - selection.capturedAt < MAX_AGE;
      return { tab, selection: valid ? selection : null, lookup: valid ? stored[`lookup:${tab.id}`] : null };
    }
    if (message.type === "ENABLE_SITE") {
      await policy(tab.url);
      const origin = `${new URL(tab.url).origin}/*`;
      if (!await chrome.permissions.contains({ origins: [origin] })) throw new Error("Site permission was not granted.");
      const id = `prospect-${new URL(tab.url).hostname.replace(/[^a-z0-9]/gi, "-")}`;
      const registered = await chrome.scripting.getRegisteredContentScripts({ ids: [id] });
      if (!registered.length) await chrome.scripting.registerContentScripts([{ id, matches: [origin], js: ["content.js"], runAt: "document_idle", persistAcrossSessions: true }]);
      await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
      return true;
    }
    throw new Error("Unsupported extension action.");
  })().then(value => respond({ value })).catch(error => respond({ error: error.message }));
  return true;
});
