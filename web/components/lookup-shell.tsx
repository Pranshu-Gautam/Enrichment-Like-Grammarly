"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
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
  const [items, setItems] = useState<LookupListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [token, setTokenState] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  async function refresh() {
    setLoading(true);
    try {
      const data = await listLookups();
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
      </div>
      {loading ? (
        <div className="card">Loading lookups...</div>
      ) : (
        <div className="list">
          {items.map((item) => (
            <Link className="list-item" key={item.id} href={`/lookups/${item.id}`}>
              <h4>{item.selected_text}</h4>
              <ModeNotice mode={item.source_mode} />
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
    </div>
  );
}
