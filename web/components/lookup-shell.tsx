"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import type { Candidate } from "../lib/api";
import { createLookup, getToken, listLookups, LookupListItem, resolveLookup, setToken } from "../lib/api";
import { StatusBadge } from "./status-badge";
import { ModeNotice } from "./mode-notice";

const SAMPLE_CONTEXT = {
  selected_text: "Maya Johnson",
  page_url: "https://www.linkedin.com/in/maya-johnson",
  page_title: "Maya Johnson at Northwind | LinkedIn",
  context_snippet: "Maya Johnson is the VP Revenue Operations at Northwind and oversees sales efficiency.",
};

export function LookupShell() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [pendingId, setPendingId] = useState("");
  const [items, setItems] = useState<LookupListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [token, setTokenState] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  async function refresh() {
    setLoading(true);
    try {
      const data = await listLookups(query, offset);
      setItems(data);
      setError("");
    } catch (fetchError) {
      setError(fetchError instanceof Error ? fetchError.message : "Failed to load lookups");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const existingToken = getToken();
    setTokenState(existingToken);
    setReady(true);
    if (!existingToken) {
      setLoading(false);
      return;
    }
    void refresh();
  }, []);

  useEffect(() => {
    if (!token) return;
    const timer = setTimeout(() => void refresh(), 250);
    return () => clearTimeout(timer);
  }, [query, offset, token]);

  async function startLookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setCandidates([]);
    const form = new FormData(event.currentTarget);
    try {
      const resolved = await resolveLookup({ selected_text: String(form.get("name")), page_url: String(form.get("url")), page_title: "Manual lookup", context_snippet: String(form.get("context") || "") });
      if (!resolved.candidates.length) throw new Error("No matching prospect found. Add an employer or a profile page.");
      setPendingId(resolved.lookup_id);
      if (resolved.selected_candidate) {
        const result = await createLookup({ lookup_id: resolved.lookup_id, candidate_id: resolved.selected_candidate.id });
        router.push(`/lookups/${result.id}`);
      } else setCandidates(resolved.candidates);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Lookup failed."); }
    finally { setBusy(false); }
  }

  async function chooseCandidate(id: string) {
    setBusy(true);
    try { const result = await createLookup({ lookup_id: pendingId, candidate_id: id }); router.push(`/lookups/${result.id}`); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Lookup failed."); }
    finally { setBusy(false); }
  }

  async function runSampleLookup() {
    setBusy(true);
    try {
      const resolved = await resolveLookup(SAMPLE_CONTEXT);
      if (!resolved.candidates.length) {
        throw new Error("No matching prospect found. No synthetic match was substituted.");
      }
      await createLookup({
        lookup_id: resolved.lookup_id,
        candidate_id: resolved.selected_candidate?.id || resolved.candidates[0]?.id,
      });
      await refresh();
    } catch (lookupError) {
      setError(lookupError instanceof Error ? lookupError.message : "Lookup failed");
    } finally {
      setBusy(false);
    }
  }

  if (!ready) {
    return <div className="card">Loading workspace...</div>;
  }

  if (!token) {
    return (
      <div className="card">
        <h3>Sign in required</h3>
        <p className="muted">Authenticate from the landing page before you use the team console.</p>
      </div>
    );
  }

  return (
    <div className="grid">
      <section className="workspace-intro"><div><p className="eyebrow">YOUR RESEARCH WORKSPACE</p><h1>Know who you’re reaching.</h1><p className="muted">A useful brief, its evidence, and your next step — in one place.</p></div><Link className="pill" href="/settings">Manage site access ↗</Link></section>
      <section className="card">
        <h3>Research a prospect</h3>
        <p className="muted">Use a profile or company page on a site enabled in Settings.</p>
        <form className="form lookup-form" onSubmit={startLookup}>
          <label>Full name<input name="name" placeholder="Alex Morgan" maxLength={160} minLength={2} required /></label>
          <label>Profile or company page<input name="url" type="url" placeholder="https://www.linkedin.com/in/…" maxLength={2048} required /></label>
          <label className="wide">Employer or context (optional)<textarea name="context" placeholder="Add a role or employer to distinguish people with the same name." maxLength={320} /></label>
          <button className="btn" disabled={busy} type="submit">{busy ? "Researching…" : "Build prospect brief →"}</button>
        </form>
        {candidates.length ? <div className="list" aria-label="Candidate matches"><h4>Confirm the right person</h4>{candidates.map(candidate => <div className="list-item" key={candidate.id}><h4>{candidate.full_name}</h4><p>{candidate.role} · {candidate.company}</p><p className="muted">{candidate.summary}</p><button className="btn secondary" disabled={busy} onClick={() => void chooseCandidate(candidate.id)}>Use this match</button></div>)}</div> : null}
      </section>
      <div className="card">
        <div className="actions" style={{ justifyContent: "space-between" }}>
          <div>
            <h3>Lookup history</h3>
            <p className="muted">Saved prospect research, dossiers, and HubSpot sync attempts.</p>
          </div>
          <div className="actions">
            <button className="btn" onClick={() => void runSampleLookup()} disabled={busy}>
              {busy ? "Running..." : "Look up example name"}
            </button>
            <button
              className="btn secondary"
              onClick={() => {
                setToken(null);
                setTokenState(null);
                location.href = "/";
              }}
            >
              Sign out
            </button>
          </div>
        </div>
        {error ? <div className="status danger" style={{ marginTop: 12 }}>{error}</div> : null}
        <label className="search-label">Search research<input type="search" value={query} onChange={event => { setOffset(0); setQuery(event.target.value); }} placeholder="Search prospect names" /></label>
      </div>
      {loading ? (
        <div className="card">Loading lookups...</div>
      ) : (
        <div className="list">
          {items.map((item) => (
            <Link className="list-item" key={item.id} href={`/lookups/${item.id}`}>
              <h4>{item.selected_text}</h4>
              <span className="pill">{item.source_mode === "demo" ? "Demo · synthetic research" : item.source_mode === "live" ? "Live · provider output" : "Unknown provenance"}</span>
              <p className="muted">{item.quick_brief_json?.summary || item.page_title || "Pending enrichment"}</p>
              <div className="meta">
                <StatusBadge label={item.quick_status} />
                <StatusBadge label={item.deep_status} />
                <StatusBadge label={item.hubspot_status} />
              </div>
            </Link>
          ))}
          {!items.length ? (
            <div className="card">
              <h3>No lookups yet</h3>
              <p className="muted">Use the Chrome extension or run the sample lookup to populate this workspace.</p>
            </div>
          ) : null}
        </div>
      )}
      <div className="actions"><button className="btn secondary" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - 30))}>Previous</button><span className="muted">Page {Math.floor(offset / 30) + 1}</span><button className="btn secondary" disabled={items.length < 30 || loading} onClick={() => setOffset(offset + 30)}>Next</button></div>
    </div>
  );
}
