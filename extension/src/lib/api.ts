export type SelectionPayload = {
  tabId?: number;
  selectedText: string;
  pageUrl: string;
  pageTitle: string;
  contextSnippet: string;
  capturedAt: number;
};

export type AuthResponse = {
  access_token: string;
};

export type Candidate = {
  id: string;
  full_name: string;
  role?: string | null;
  company?: string | null;
  summary: string;
  confidence: number;
  provider: string;
};

export type ResolveResponse = {
  lookup_id: string;
  source_mode: "demo" | "live" | "unknown";
  auto_selected: boolean;
  selected_candidate?: Candidate | null;
  candidates: Candidate[];
};

export type LookupDetail = {
  id: string;
  source_mode: "demo" | "live" | "unknown";
  quick_status: string;
  deep_status: string;
  hubspot_status: string;
  last_error?: string | null;
  quick_brief_json: {
    summary?: string;
    person?: { full_name?: string; role?: string; company?: string; linkedin_url?: string };
    talking_points?: string[];
    recent_signals?: string[];
  };
  deep_dossier_json: {
    source_mode?: string;
    headline?: string;
    recommended_outreach?: string[];
    career_timeline?: string[];
    likely_priorities?: string[];
    pain_points?: string[];
    relationship_signals?: string[];
  };
  contacts: Array<{
    id: string;
    kind: string;
    value: string;
    confidence_tier: string;
    provider: string;
  }>;
  findings?: Array<{ id: string; title: string; detail: string; evidence_status?: string; evidence?: Array<{ source_url: string; quote: string }> }>;
  sources?: Array<{ id: string; title: string; url: string; snippet: string }>;
};

export type IntegrationStatus = {
  research_mode: "demo" | "live" | "unknown";
  research_ready: boolean;
  hubspot_mode: "demo" | "live" | "unavailable";
};

export function getIntegrationStatus(): Promise<IntegrationStatus> {
  return request("/v1/settings/integrations");
}

const DEFAULT_API_BASE = "http://127.0.0.1:8000";

function normalizeApiBaseUrl(value?: string): string {
  const trimmed = value?.trim();
  if (!trimmed) {
    return DEFAULT_API_BASE;
  }
  if (trimmed.includes("localhost:8000")) {
    return DEFAULT_API_BASE;
  }
  return trimmed.replace(/^http:\/\/localhost(?=[:/]|$)/i, "http://127.0.0.1");
}

async function withBaseUrl<T>(handler: (apiBaseUrl: string) => Promise<T>): Promise<T> {
  const stored = await chrome.storage.local.get(["apiBaseUrl"]);
  const apiBaseUrl = normalizeApiBaseUrl(stored.apiBaseUrl);
  await chrome.storage.local.set({ apiBaseUrl });
  return handler(apiBaseUrl);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const auth = await chrome.storage.local.get(["token"]);
  return withBaseUrl(async (apiBaseUrl) => {
    const headers = new Headers(init?.headers);
    headers.set("Content-Type", "application/json");
    if (auth.token) {
      headers.set("Authorization", `Bearer ${auth.token}`);
    }
    let response: Response;
    try {
      response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers });
    } catch {
      throw new Error(`Unable to reach the API at ${apiBaseUrl}. Make sure the backend is running, then reload the extension.`);
    }
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || "Request failed");
    }
    return response.json() as Promise<T>;
  });
}

export async function login(email: string, password: string): Promise<void> {
  const response = await request<AuthResponse>("/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  await chrome.storage.local.set({ token: response.access_token });
}

export async function register(workspaceName: string, fullName: string, email: string, password: string): Promise<void> {
  const response = await request<AuthResponse>("/v1/auth/register", {
    method: "POST",
    body: JSON.stringify({
      workspace_name: workspaceName,
      full_name: fullName,
      email,
      password,
    }),
  });
  await chrome.storage.local.set({ token: response.access_token });
}

export function resolveLookup(selection: SelectionPayload): Promise<ResolveResponse> {
  return request("/v1/lookups/resolve", {
    method: "POST",
    body: JSON.stringify({
      selected_text: selection.selectedText,
      page_url: selection.pageUrl,
      page_title: selection.pageTitle,
      context_snippet: selection.contextSnippet,
    }),
  });
}

export function createLookup(lookupId: string, candidateId?: string): Promise<LookupDetail> {
  return request("/v1/lookups", {
    method: "POST",
    body: JSON.stringify({ lookup_id: lookupId, candidate_id: candidateId }),
  });
}

export function getLookup(lookupId: string): Promise<LookupDetail> {
  return request(`/v1/lookups/${lookupId}`);
}

export function deepenLookup(lookupId: string): Promise<{ lookup_id: string; deep_status: string }> {
  return request(`/v1/lookups/${lookupId}/deepen`, { method: "POST" });
}

export function previewLookup(lookupId: string, contactId: string): Promise<Record<string, unknown>> {
  return request(`/v1/lookups/${lookupId}/hubspot-preview?${new URLSearchParams(contactId ? { contact_id: contactId } : {})}`);
}

export function syncLookup(lookupId: string, contactId = ""): Promise<{ lookup_status: string; export?: { result_json?: { message?: string } } }> {
  return request(`/v1/lookups/${lookupId}/hubspot-sync`, {
    method: "POST",
    body: JSON.stringify({ include_inferred: false, ...(contactId ? { contact_id: contactId } : {}) }),
  });
}

export async function signOut(): Promise<void> {
  await chrome.storage.local.remove(["token"]);
}
