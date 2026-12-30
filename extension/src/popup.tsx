import { FormEvent, StrictMode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./main.css";
import { createLookup, deepenLookup, getLookup, getIntegrationStatus, IntegrationStatus, login, LookupDetail, previewLookup, register, resolveLookup, SelectionPayload, signOut, syncLookup } from "./lib/api";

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
  const [activeUrl, setActiveUrl] = useState("");
  const [apiServer, setApiServer] = useState("http://127.0.0.1:8000");
  const [copied, setCopied] = useState(false);
  const contextEpoch = useRef(0);
  const [crmPreview, setCrmPreview] = useState<Record<string, unknown> | null>(null);
  const [contactId, setContactId] = useState("");

  async function refreshContext() {
    const epoch = ++contextEpoch.current;
    if (!chrome.runtime?.sendMessage) return;
    const response = await chrome.runtime.sendMessage({ type: "CURRENT_CONTEXT" });
    if (response.error) { setError(response.error); return; }
    const context = response.value;
    setActiveUrl(context.tab?.url || "");
    setSelection(context.selection);
    setCandidates([]);
    setDetail(null);
    if (context.selection && context.lookup?.selectedText === context.selection.selectedText && context.lookup?.pageUrl === context.selection.pageUrl) {
      try { const saved = await getLookup(context.lookup.id); if (epoch === contextEpoch.current) setDetail(saved); } catch { if (epoch === contextEpoch.current) setError("Saved research could not be restored. Try a new lookup."); }
    }
  }

  async function rememberLookup(result: LookupDetail) {
    if (selection?.tabId) await chrome.storage.local.set({ [`lookup:${selection.tabId}`]: { id: result.id, selectedText: selection.selectedText, pageUrl: selection.pageUrl } });
  }

  async function enableSite() {
    try {
      const origin = new URL(activeUrl).origin;
      if (!await chrome.permissions.request({ origins: [`${origin}/*`] })) throw new Error("Site access was not granted.");
      const response = await chrome.runtime.sendMessage({ type: "ENABLE_SITE" });
      if (response.error) throw new Error(response.error);
      setError("");
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Could not enable this site."); }
  }

  async function saveServer() {
    try {
      const url = new URL(apiServer);
      if (url.protocol !== "https:" && !(url.protocol === "http:" && ["127.0.0.1", "localhost"].includes(url.hostname))) throw new Error("Use HTTPS for a remote API server.");
      if (!await chrome.permissions.request({ origins: [`${url.origin}/*`] })) throw new Error("API server access was not granted.");
      await chrome.storage.local.set({ apiBaseUrl: url.origin });
      setIntegrations(await getIntegrationStatus());
      setError("");
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Could not save server."); }
  }

  async function captureSelectionFromActiveTab(): Promise<SelectionPayload | null> {
    const response = await chrome.runtime.sendMessage({ type: "CAPTURE_CURRENT" });
    if (response.error) throw new Error(response.error);
    return response.value;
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
    void chrome.storage.local.get(["currentSelection", "apiBaseUrl"]).then((value) => {
      if (!chrome.runtime?.sendMessage) setSelection(value.currentSelection || null);
      setApiServer(value.apiBaseUrl || "http://127.0.0.1:8000");
    });
    void refreshContext();
    const onChanged = (changes: Record<string, chrome.storage.StorageChange>) => {
      if (changes.currentSelection) void refreshContext();
      if (changes.captureError?.newValue) setError(changes.captureError.newValue);
    };
    chrome.storage.onChanged?.addListener(onChanged);
    void chrome.storage.local.get(["token"]).then((value) => setToken(value.token || ""));
    void getIntegrationStatus().then(setIntegrations).catch(() => setError("Research mode unavailable. Check the API connection."));
    return () => chrome.storage.onChanged?.removeListener(onChanged);
  }, []);

  useEffect(() => {
    if (!detail || (!["queued", "running"].includes(detail.deep_status) && detail.hubspot_status !== "running")) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    let delay = 1000;
    async function poll() {
      try {
        const next = await getLookup(detail!.id);
        if (!active) return;
        setDetail(next);
        if (!["queued", "running"].includes(next.deep_status) && next.hubspot_status !== "running") return;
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
  }, [detail?.id, detail?.deep_status, detail?.hubspot_status]);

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
        await rememberLookup(detailResponse);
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
      await rememberLookup(detailResponse);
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
      if (detail.source_mode !== "demo" && integrations?.hubspot_mode !== "demo" && !crmPreview) {
        setCrmPreview(await previewLookup(detail.id, contactId));
        return;
      }
      const result = await syncLookup(detail.id, contactId);
      setCrmPreview(null);
      setDetail({ ...detail, hubspot_status: result.lookup_status });
      if (result.export?.result_json?.message) setError(result.export.result_json.message);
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
    const stored = await chrome.storage.local.get(null);
    await chrome.storage.local.remove(Object.keys(stored).filter(key => key.startsWith("selection:") || key.startsWith("lookup:") || key === "currentSelection"));
  }

  if (!token) {
    return (
      <div className="app">
        <div className="panel stack">
          <div>
            <h1>Team login</h1>
            <p className="muted">Keep your research beside the page.</p>
            <label>API server<input aria-label="API server" value={apiServer} onChange={event => setApiServer(event.target.value)} /></label>
            <button type="button" className="btn secondary" onClick={() => void saveServer()}>Save server</button>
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
            <p className="eyebrow">PROSPECT RESEARCH</p>
            <h2>Current selection</h2>
            <p className="muted">{selection ? selection.pageTitle : "No supported selection detected yet."}</p>
          </div>
          <div className="actions">
            <button className="btn secondary" disabled={busy === "selection"} onClick={() => void refreshSelection()}>
              {busy === "selection" ? "Refreshing..." : "Refresh selection"}
            </button>
            {activeUrl.startsWith("http") ? <button className="btn secondary" onClick={() => void enableSite()}>Enable selection button on this site</button> : null}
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
            <button className="btn secondary" onClick={async () => { try { await navigator.clipboard.writeText(detail.quick_brief_json.summary || ""); setCopied(true); setTimeout(() => setCopied(false), 1800); } catch { setError("Clipboard unavailable. Select and copy the brief manually."); } }}>{copied ? "Copied" : "Copy brief"}</button>
            <button className="btn secondary" onClick={() => { setDetail(null); setCandidates([]); setLookupId(""); }}>Wrong person? Start again</button>
            {detail.last_error ? <p className="status danger" role="status">{detail.last_error}</p> : null}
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
                {busy === "sync" ? "Working..." : detail.source_mode === "demo" || integrations?.hubspot_mode === "demo" ? "Preview HubSpot export" : crmPreview ? "Confirm HubSpot export" : "Review HubSpot export"}
              </button>
            </div>
            {crmPreview ? <section className="list-item stack"><h4>Review CRM fields</h4><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{JSON.stringify(crmPreview.properties, null, 2)}</pre><p>Destination: this workspace’s HubSpot connection.</p><label>Existing HubSpot contact ID (optional)<input inputMode="numeric" value={contactId} onChange={event => { setContactId(event.target.value); setCrmPreview(null); }} /></label><button className="btn secondary" onClick={() => setCrmPreview(null)}>Cancel export</button></section> : null}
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

          {detail.findings?.length ? <section className="panel stack"><h3>Inspect the evidence</h3>{detail.findings.map(finding => <article className="list-item stack" key={finding.id}><span className="pill">{finding.evidence_status === "source_matched" ? "Snippet matched" : "Not independently verified"}</span><h4>{finding.title}</h4><p>{finding.detail}</p>{finding.evidence?.map((e, index) => <details key={index}><summary>View source excerpt</summary><p>“{e.quote}”</p><a href={/^https?:\/\//i.test(e.source_url) ? e.source_url : "#"} target="_blank" rel="noreferrer">Open source ↗</a></details>)}</article>)}</section> : null}

          {detail.deep_dossier_json.headline ? (
            <div className="panel stack">
              <ModeNotice mode={detail.deep_dossier_json.source_mode} />
              <h3>{detail.deep_dossier_json.headline}</h3>
              {(["career_timeline", "likely_priorities", "pain_points", "relationship_signals"] as const).map(section => detail.deep_dossier_json[section]?.length ? <section key={section}><h4>{section.replaceAll("_", " ")}</h4>{detail.deep_dossier_json[section]?.map((item, index) => <p className="list-item" key={index}>{item}</p>)}</section> : null)}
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
