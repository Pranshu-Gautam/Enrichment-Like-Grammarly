"use client";

export type AuthResponse = {
  access_token: string;
  user: { id: string; email: string; full_name: string; workspace_id: string };
  workspace: { id: string; name: string; slug: string; settings_json: Record<string, unknown> };
};

export type LookupListItem = {
  id: string;
  source_mode: "demo" | "live" | "unknown";
  selected_text: string;
  page_title: string;
  resolved_status: string;
  quick_status: string;
  deep_status: string;
  hubspot_status: string;
  created_at: string;
  updated_at: string;
  quick_brief_json: {
    summary?: string;
  };
};

export type Candidate = {
  id: string;
  full_name: string;
  role?: string | null;
  company?: string | null;
  linkedin_url?: string | null;
  summary: string;
  confidence: number;
  is_selected: boolean;
  provider: string;
};

export type LookupDetail = {
  id: string;
  source_mode: "demo" | "live" | "unknown";
  selected_text: string;
  page_url: string;
  page_title: string;
  context_snippet: string;
  resolved_status: string;
  quick_status: string;
  deep_status: string;
  hubspot_status: string;
  quick_brief_json: {
    summary?: string;
    person?: { full_name?: string; role?: string; company?: string; linkedin_url?: string };
    talking_points?: string[];
    recent_signals?: string[];
    contact_summary?: { verified?: number; provider_sourced?: number; inferred?: number; unverified?: number; demo?: number };
    source_mode?: string;
    claims?: EvidenceClaim[];
  };
  deep_dossier_json: {
    claims?: EvidenceClaim[];
    source_mode?: string;
    headline?: string;
    career_timeline?: string[];
    likely_priorities?: string[];
    pain_points?: string[];
    relationship_signals?: string[];
    recommended_outreach?: string[];
    contact_strategy?: { primary?: string[]; fallback?: string[] };
  };
  last_error?: string | null;
  created_at: string;
  updated_at: string;
  candidates: Candidate[];
  contacts: Array<{
    id: string;
    kind: string;
    value: string;
    confidence_tier: string;
    provider: string;
    source_url?: string | null;
    notes: string;
  }>;
  sources: Array<{
    id: string;
    title: string;
    url: string;
    snippet: string;
    source_type: string;
    provider: string;
    credibility: string;
    publisher?: string;
    published_at?: string;
    retrieved_at?: string;
  }>;
  findings: Array<{
    id: string;
    category: string;
    title: string;
    detail: string;
    citations_json: string[];
    evidence?: Array<{ source_url: string; quote: string }>;
    evidence_status?: string;
    is_hypothesis?: boolean;
  }>;
  crm_exports: Array<{
    id: string;
    target: string;
    status: string;
    external_object_id?: string | null;
    payload_json: Record<string, unknown>;
    result_json: Record<string, unknown>;
    created_at: string;
  }>;
};

export type EvidenceClaim = {
  title: string; detail: string; category: string;
  evidence_status?: string; is_hypothesis?: boolean;
  evidence?: Array<{ source_url: string; quote: string }>;
};

export type ResolveResponse = {
  lookup_id: string;
  source_mode: "demo" | "live" | "unknown";
  auto_selected: boolean;
  selected_candidate?: Candidate | null;
  candidates: Candidate[];
};

export type IntegrationStatus = {
  perplexity: boolean;
  hubspot: boolean;
  queue_mode: string;
  research_mode: "demo" | "live" | "unknown";
  research_ready: boolean;
  hubspot_mode: "demo" | "live" | "unavailable";
};

export type WorkspaceSettings = {
  hubspot_default_owner: string;
  sync_inferred_contacts: boolean;
  allowed_host_patterns: string[];
};

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(
  /^http:\/\/localhost(?=[:/]|$)/i,
  "http://127.0.0.1",
);
const TOKEN_KEY = "prospect_lookup_token";

export function getToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (typeof window === "undefined") {
    return;
  }
  if (!token) {
    localStorage.removeItem(TOKEN_KEY);
    return;
  }
  localStorage.setItem(TOKEN_KEY, token);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Content-Type", "application/json");
  const token = getToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers, cache: "no-store" });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || "Request failed");
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function register(payload: {
  workspace_name: string;
  full_name: string;
  email: string;
  password: string;
}): Promise<AuthResponse> {
  return request<AuthResponse>("/v1/auth/register", { method: "POST", body: JSON.stringify(payload) });
}

export function login(payload: { email: string; password: string }): Promise<AuthResponse> {
  return request<AuthResponse>("/v1/auth/login", { method: "POST", body: JSON.stringify(payload) });
}

export function listLookups(q = "", offset = 0): Promise<LookupListItem[]> {
  return request<LookupListItem[]>(`/v1/lookups?${new URLSearchParams({ q, offset: String(offset), limit: "30" })}`);
}

export function resolveLookup(payload: {
  selected_text: string;
  page_url: string;
  page_title: string;
  context_snippet: string;
}): Promise<ResolveResponse> {
  return request<ResolveResponse>("/v1/lookups/resolve", { method: "POST", body: JSON.stringify(payload) });
}

export function createLookup(payload: { lookup_id: string; candidate_id?: string | null }): Promise<LookupDetail> {
  return request<LookupDetail>("/v1/lookups", { method: "POST", body: JSON.stringify(payload) });
}

export function getLookup(id: string): Promise<LookupDetail> {
  return request<LookupDetail>(`/v1/lookups/${id}`);
}

export function deepenLookup(id: string): Promise<{ lookup_id: string; deep_status: string; job_mode: string }> {
  return request(`/v1/lookups/${id}/deepen`, { method: "POST" });
}

export function syncHubSpot(id: string, includeInferred = false): Promise<{
  export: LookupDetail["crm_exports"][number];
  lookup_status: string;
}> {
  return request(`/v1/lookups/${id}/hubspot-sync`, {
    method: "POST",
    body: JSON.stringify({ include_inferred: includeInferred }),
  });
}

export function connectHubSpot(access_token: string): Promise<void> {
  return request("/v1/settings/hubspot", { method: "PUT", body: JSON.stringify({ access_token }) });
}
export function disconnectHubSpot(): Promise<void> { return request("/v1/settings/hubspot", { method: "DELETE" }); }
export function previewHubSpot(id: string, contactId = ""): Promise<Record<string, unknown>> {
  return request(`/v1/lookups/${id}/hubspot-preview?${new URLSearchParams(contactId ? { contact_id: contactId } : {})}`);
}
export function deleteLookup(id: string): Promise<void> { return request(`/v1/lookups/${id}`, { method: "DELETE" }); }

export function confirmHubSpot(id: string, contactId = ""): Promise<{ lookup_status: string }> {
  return request(`/v1/lookups/${id}/hubspot-sync`, { method: "POST", body: JSON.stringify({ include_inferred: false, ...(contactId ? { contact_id: contactId } : {}) }) });
}

export function getWorkspaceSettings(): Promise<WorkspaceSettings> {
  return request<WorkspaceSettings>("/v1/settings/workspace");
}

export function updateWorkspaceSettings(payload: WorkspaceSettings): Promise<WorkspaceSettings> {
  return request<WorkspaceSettings>("/v1/settings/workspace", { method: "PUT", body: JSON.stringify(payload) });
}

export function getIntegrationStatus(): Promise<IntegrationStatus> {
  return request<IntegrationStatus>("/v1/settings/integrations");
}
