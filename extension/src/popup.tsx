import { FormEvent, StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./main.css";
import { createLookup, deepenLookup, getLookup, getIntegrationStatus, IntegrationStatus, login, LookupDetail, register, resolveLookup, SelectionPayload, signOut, syncLookup } from "./lib/api";

type Candidate = {
  id: string;
  full_name: string;
  role?: string | null;
  company?: string | null;
  summary: string;
  confidence: number;
  provider: string;
};

function ModeNotice({ mode }: { mode?: string }) {
  return <p className="status warning" role="note">{mode === "demo"
    ? "Demo data — synthetic examples, not verified research. CRM actions are previews only."
    : mode === "live"
      ? "Live research — provider output is not independently verified."
      : "Research mode unknown. Treat results as unverified; start a new lookup before syncing."}</p>;
}

function App() {
  const [selection, setSelection] = useState<SelectionPayload | null>(null);
  const [token, setToken] = useState<string>("");
  const [mode, setMode] = useState<"login" | "register">("login");
  const [lookupId, setLookupId] = useState<string>("");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [detail, setDetail] = useState<LookupDetail | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [integrations, setIntegrations] = useState<IntegrationStatus | null>(null);
  const [resolvedMode, setResolvedMode] = useState<string>("unknown");

  async function captureSelectionFromActiveTab(): Promise<SelectionPayload | null> {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id || !tab.url || !/^https?:/i.test(tab.url)) {
      return null;
    }
    const injected = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => {
        const MAX_SNIPPET = 320;

        function getContainerText(selection: Selection): string {
          const parent = selection.anchorNode?.parentElement;
          const container = parent?.closest<HTMLElement>("article, main, section, div") || document.body;
          return (container.innerText || document.body.innerText || "").replace(/\s+/g, " ").trim();
        }

        function boundedSnippet(fullText: string, selectedText: string): string {
          if (!fullText) {
            return "";
          }
          const normalized = fullText.toLowerCase();
          const index = normalized.indexOf(selectedText.toLowerCase());
          if (index === -1) {
            return fullText.slice(0, MAX_SNIPPET);
          }
          const start = Math.max(0, index - 110);
          const end = Math.min(fullText.length, index + selectedText.length + 180);
          return fullText.slice(start, end);
        }

        const selection = window.getSelection();
        const selectedText = selection?.toString().trim();
        if (!selection || !selectedText || selectedText.length < 2) {
          return null;
        }
        return {
          selectedText,
          pageUrl: window.location.href,
          pageTitle: document.title,
          contextSnippet: boundedSnippet(getContainerText(selection), selectedText),
          capturedAt: Date.now(),
        };
      },
    });
    return injected[0]?.result || null;
  }

  async function refreshSelection() {
    setBusy("selection");
    setError("");
    try {
      const captured = await captureSelectionFromActiveTab();
      if (!captured) {
        setError("No highlighted name found on the current page. Highlight text first, then reopen or refresh the popup.");
        return;
      }
      await chrome.storage.local.set({ currentSelection: captured });
      setSelection(captured);
    } catch (captureError) {
      setError(captureError instanceof Error ? captureError.message : "Selection capture failed");
    } finally {
      setBusy("");
    }
  }

  useEffect(() => {
    void chrome.storage.local.get(["currentSelection"]).then((value) => setSelection(value.currentSelection || null));
    void chrome.storage.local.get(["token"]).then((value) => setToken(value.token || ""));
    void getIntegrationStatus().then(setIntegrations).catch(() => setError("Research mode unavailable. Check the API connection."));
  }, []);

  useEffect(() => {
    if (!detail || !["queued", "running"].includes(detail.deep_status)) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    let delay = 1000;
    async function poll() {
      try {
        const next = await getLookup(detail!.id);
        if (!active) return;
        setDetail(next);
        if (!["queued", "running"].includes(next.deep_status)) return;
        delay = Math.min(delay * 1.4, 5000);
      } catch {
        if (!active) return;
        setError("Connection interrupted. Retrying research status…");
        delay = 5000;
      }
      timer = setTimeout(poll, delay);
    }
    timer = setTimeout(poll, delay);
    return () => { active = false; clearTimeout(timer); };
  }, [detail?.id, detail?.deep_status]);

  async function handleAuthSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const email = String(formData.get("email") || "");
    const password = String(formData.get("password") || "");
    setBusy("auth");
    setError("");
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(
          String(formData.get("workspaceName") || ""),
          String(formData.get("fullName") || ""),
          email,
          password,
        );
      }
      const auth = await chrome.storage.local.get(["token"]);
      setToken(auth.token || "");
    } catch (authError) {
      setError(authError instanceof Error ? authError.message : "Authentication failed");
    } finally {
      setBusy("");
    }
  }

  async function handleResolve() {
    if (!selection) {
      return;
    }
    setBusy("resolve");
    setError("");
    try {
      const resolved = await resolveLookup(selection);
      setResolvedMode(resolved.source_mode);
      setDetail(null);
      setCandidates([]);
      setLookupId(resolved.lookup_id);
      if (!resolved.candidates.length) {
        setError("No matching prospect found. Try a more specific name or page.");
        return;
      }
      if (resolved.selected_candidate || resolved.auto_selected) {
        const detailResponse = await createLookup(resolved.lookup_id, resolved.selected_candidate?.id || resolved.candidates[0]?.id);
        setDetail(detailResponse);
        setCandidates([]);
      } else {
        setCandidates(resolved.candidates);
      }
    } catch (resolveError) {
      setError(resolveError instanceof Error ? resolveError.message : "Resolve failed");
    } finally {
      setBusy("");
    }
  }

  async function chooseCandidate(candidateId: string) {
    setBusy("lookup");
    try {
      const detailResponse = await createLookup(lookupId, candidateId);
      setDetail(detailResponse);
      setCandidates([]);
    } catch (lookupError) {
      setError(lookupError instanceof Error ? lookupError.message : "Lookup failed");
    } finally {
      setBusy("");
    }
  }

  async function handleDeepen() {
    if (!detail) {
      return;
    }
    setBusy("deepen");
    try {
      await deepenLookup(detail.id);
      const refreshed = await getLookup(detail.id);
      setDetail(refreshed);
    } catch (deepError) {
      setError(deepError instanceof Error ? deepError.message : "Deep research failed");
    } finally {
      setBusy("");
    }
  }

  async function handleSync() {
    if (!detail) {
      return;
    }
    setBusy("sync");
    try {
      const result = await syncLookup(detail.id);
      setDetail({ ...detail, hubspot_status: result.lookup_status });
    } catch (syncError) {
      setError(syncError instanceof Error ? syncError.message : "HubSpot sync failed");
    } finally {
      setBusy("");
    }
  }

  async function handleSignOut() {
    await signOut();
    setToken("");
    setCandidates([]);
    setDetail(null);
  }

  if (!token) {
    return (
      <div className="app">
        <div className="panel stack">
          <div>
            <h1>Team login</h1>
            <p className="muted">Authenticate the extension against your FastAPI backend.</p>
          </div>
          <form className="form" onSubmit={handleAuthSubmit}>
            {mode === "register" ? (
              <>
                <input name="workspaceName" placeholder="Workspace name" required />
                <input name="fullName" placeholder="Full name" required />
              </>
            ) : null}
            <input name="email" placeholder="Work email" required type="email" />
            <input name="password" placeholder="Password" required type="password" minLength={8} />
            {error ? <div className="status danger">{error}</div> : null}
            <div className="actions">
              <button className="btn" disabled={busy === "auth"} type="submit">
                {busy === "auth" ? "Working..." : mode === "login" ? "Sign in" : "Create workspace"}
              </button>
              <button className="btn secondary" type="button" onClick={() => setMode(mode === "login" ? "register" : "login")}>
                {mode === "login" ? "Need account?" : "Have account?"}
              </button>
            </div>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="app">
      {integrations ? (integrations.research_ready ? <ModeNotice mode={integrations.research_mode} />
        : <p className="status danger" role="status">Live research unavailable — provider credentials are missing.</p>)
        : <p className="status warning" role="status">Research mode unavailable until the API responds.</p>}
      <div className="panel stack">
        <div className="actions" style={{ justifyContent: "space-between" }}>
          <div>
            <h2>Current selection</h2>
            <p className="muted">{selection ? selection.pageTitle : "No supported selection detected yet."}</p>
          </div>
          <div className="actions">
            <button className="btn secondary" disabled={busy === "selection"} onClick={() => void refreshSelection()}>
              {busy === "selection" ? "Refreshing..." : "Refresh selection"}
            </button>
            <button className="btn secondary" onClick={() => void handleSignOut()}>
              Sign out
            </button>
          </div>
        </div>
        {selection ? (
          <>
            <div className="list-item">
              <h4>{selection.selectedText}</h4>
              <p className="muted">{selection.contextSnippet || selection.pageUrl}</p>
            </div>
            {!detail && !candidates.length ? (
              <button className="btn" disabled={busy === "resolve"} onClick={() => void handleResolve()}>
                {busy === "resolve" ? "Resolving..." : "Resolve prospect"}
              </button>
            ) : null}
          </>
        ) : (
          <p className="muted">Highlight a name on LinkedIn or a company page, then reopen the popup.</p>
        )}
        {error ? <div className="status danger">{error}</div> : null}
      </div>

      {candidates.length ? (
        <div className="panel stack">
          <h3>Pick the right person</h3>
          <ModeNotice mode={resolvedMode} />
          <div className="list">
            {candidates.map((candidate) => (
              <div className="list-item stack" key={candidate.id}>
                <div>
                  <h4>{candidate.full_name}</h4>
                  <p className="muted">
                    {candidate.role || "Prospect"} {candidate.company ? `at ${candidate.company}` : ""}
                  </p>
                </div>
                <span className="pill">{candidate.provider === "synthetic" ? "Demo candidate" : "Provider match — unverified"}</span>
                <button className="btn" disabled={busy === "lookup"} onClick={() => void chooseCandidate(candidate.id)}>
                  Use this match
                </button>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {detail ? (
        <>
          <div className="panel stack">
            <ModeNotice mode={detail.source_mode} />
            <div className="actions">
              <span className="status">{detail.quick_status}</span>
              <span className="status warning">{detail.deep_status}</span>
              <span className="status warning">{detail.hubspot_status === "demo" ? "demo preview — nothing sent" : detail.hubspot_status}</span>
            </div>
            <div>
              <h3>{detail.quick_brief_json.person?.full_name || selection?.selectedText}</h3>
              <p className="muted">{detail.quick_brief_json.summary}</p>
            </div>
            <div className="list">
              {(detail.quick_brief_json.talking_points || []).map((point) => (
                <div className="list-item" key={point}>
                  <p>{point}</p>
                </div>
              ))}
            </div>
            <div className="actions">
              <button className="btn warning" disabled={busy === "deepen"} onClick={() => void handleDeepen()}>
                {busy === "deepen" ? "Running..." : "Deepen"}
              </button>
              <button className="btn" disabled={busy === "sync" || detail.source_mode === "unknown"} onClick={() => void handleSync()}>
                {busy === "sync" ? "Working..." : detail.source_mode === "demo" || integrations?.hubspot_mode === "demo" ? "Preview HubSpot export" : "HubSpot sync"}
              </button>
            </div>
          </div>

          <div className="panel stack">
            <h3>Contacts</h3>
            <div className="list">
              {detail.contacts.map((contact) => (
                <div className="list-item" key={contact.id}>
                  <h4>{contact.kind}</h4>
                  <p>{contact.value}</p>
                  <span className="pill">{contact.confidence_tier}</span>
                </div>
              ))}
            </div>
          </div>

          {detail.deep_dossier_json.headline ? (
            <div className="panel stack">
              <ModeNotice mode={detail.deep_dossier_json.source_mode} />
              <h3>{detail.deep_dossier_json.headline}</h3>
              <div className="list">
                {(detail.deep_dossier_json.recommended_outreach || []).map((item) => (
                  <div className="list-item" key={item}>
                    <p>{item}</p>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
