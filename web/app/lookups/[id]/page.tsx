"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { confirmHubSpot, createLookup, deleteLookup, deepenLookup, getIntegrationStatus, getLookup, LookupDetail, previewHubSpot, syncHubSpot } from "../../../lib/api";
import { StatusBadge } from "../../../components/status-badge";
import { ModeNotice } from "../../../components/mode-notice";
import { EvidenceCard } from "../../../components/evidence-card";

export default function LookupDetailPage() {
  const params = useParams<{ id: string }>();
  const [lookup, setLookup] = useState<LookupDetail | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"" | "deepen" | "sync">("");
  const [hubspotMode, setHubspotMode] = useState<string>("unavailable");
  const [copied, setCopied] = useState(false);
  const [draft, setDraft] = useState("");
  const [showMatches, setShowMatches] = useState(false);
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null);
  const [contactId, setContactId] = useState("");

  async function refresh() {
    if (!params?.id) {
      return;
    }
    try {
      const data = await getLookup(params.id);
      setLookup(data);
      setError("");
    } catch (fetchError) {
      setError(fetchError instanceof Error ? fetchError.message : "Failed to load lookup");
    }
  }

  useEffect(() => {
    void refresh();
    void getIntegrationStatus().then((status) => setHubspotMode(status.hubspot_mode)).catch(() => setHubspotMode("unavailable"));
  }, [params?.id]);

  useEffect(() => {
    if (!lookup || (!["queued", "running"].includes(lookup.deep_status) && lookup.hubspot_status !== "running")) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    let delay = 1000;
    async function poll() {
      try {
        const next = await getLookup(lookup!.id);
        if (!active) return;
        setLookup(next);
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
  }, [lookup?.id, lookup?.deep_status, lookup?.hubspot_status]);

  async function handleDeepen() {
    if (!lookup) {
      return;
    }
    setBusy("deepen");
    try {
      await deepenLookup(lookup.id);
      await refresh();
    } catch (actionError) {
      setError(actionError instanceof Error ? actionError.message : "Deep research failed");
    } finally {
      setBusy("");
    }
  }

  async function handleSync() {
    if (!lookup) {
      return;
    }
    setBusy("sync");
    try {
      if (lookup.source_mode !== "demo" && hubspotMode !== "demo" && !preview) {
        setPreview(await previewHubSpot(lookup.id, contactId));
        return;
      }
      await confirmHubSpot(lookup.id, contactId);
      setPreview(null);
      await refresh();
    } catch (actionError) {
      setError(actionError instanceof Error ? actionError.message : "HubSpot sync failed");
    } finally {
      setBusy("");
    }
  }

  if (!lookup) {
    return <main className="card">{error || "Loading lookup..."}</main>;
  }

  const person = lookup.quick_brief_json.person;
  const contactSummary = lookup.quick_brief_json.contact_summary;

  return (
    <main className="grid">
      <ModeNotice mode={lookup.source_mode} />
      <div className="card">
        <div className="actions" style={{ justifyContent: "space-between" }}>
          <div>
            <Link className="pill" href="/lookups">
              Back to lookups
            </Link>
            <h3 style={{ marginTop: 16 }}>{person?.full_name || lookup.selected_text}</h3>
            <p className="muted">
              {person?.role || "Prospect"} {person?.company ? `at ${person.company}` : ""} on {lookup.page_title}
            </p>
          </div>
          <div className="actions">
            <button className="btn warning" onClick={() => void handleDeepen()} disabled={busy !== ""}>
              {busy === "deepen" ? "Running..." : "Deepen dossier"}
            </button>
            <button className="btn" onClick={() => void handleSync()} disabled={busy !== "" || lookup.source_mode === "unknown"}>
              {busy === "sync" ? "Working..." : lookup.source_mode === "demo" || hubspotMode === "demo" ? "Preview HubSpot export" : preview ? "Confirm HubSpot export" : "Sync to HubSpot"}
            </button>
          </div>
        </div>
        <div className="meta">
          <StatusBadge label={lookup.quick_status} />
          <StatusBadge label={lookup.deep_status} />
          <StatusBadge label={lookup.hubspot_status} />
        </div>
        {error ? <div className="status danger" style={{ marginTop: 12 }}>{error}</div> : null}
        {lookup.last_error ? <p className="status danger" role="status">{lookup.last_error}</p> : null}
        {preview ? <section className="list-item stack"><h4>Review the CRM handoff</h4><p>Destination: this workspace’s HubSpot connection.</p><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{JSON.stringify(preview.properties, null, 2)}</pre><p>{String((preview.notes as Record<string, unknown>)?.summary || "")}</p>{preview.requires_contact_id ? <p className="status warning">No eligible email is available. Enter an existing contact ID to attach the note.</p> : null}<label>Existing HubSpot contact ID (optional)<input inputMode="numeric" pattern="[0-9]+" value={contactId} onChange={event => { setContactId(event.target.value); setPreview(null); }} /></label><button className="btn secondary" onClick={() => setPreview(null)}>Cancel export</button></section> : null}
        <div className="actions" style={{ marginTop: 16 }}>
          <button className="btn secondary" onClick={async () => { try { await navigator.clipboard.writeText(lookup.quick_brief_json.summary || ""); setCopied(true); setTimeout(() => setCopied(false), 1800); } catch { setError("Clipboard unavailable. Select and copy the brief manually."); } }}>{copied ? "Copied ✓" : "Copy brief"}</button>
          <button className="btn secondary" onClick={() => setShowMatches(!showMatches)}>Wrong person? Review matches</button>
          <span className="muted">Updated {new Date(lookup.updated_at).toLocaleString()}</span>
          <button className="btn secondary" onClick={async () => { if (!window.confirm("Delete this saved research and its local export history? HubSpot records are kept.")) return; try { await deleteLookup(lookup.id); location.href = "/lookups"; } catch (failure) { setError(failure instanceof Error ? failure.message : "Delete failed."); } }}>Delete saved research</button>
        </div>
        {showMatches ? <div className="list" aria-label="Alternative matches">{lookup.candidates.map(candidate => <div key={candidate.id} className="list-item"><h4>{candidate.full_name}</h4><p>{candidate.role} · {candidate.company}</p><p className="muted">{candidate.summary}</p><button className="btn secondary" disabled={busy !== ""} onClick={async () => { setBusy("deepen"); try { setLookup(await createLookup({ lookup_id: lookup.id, candidate_id: candidate.id })); setShowMatches(false); } catch (failure) { setError(failure instanceof Error ? failure.message : "Could not change match."); } finally { setBusy(""); } }}>Research this match</button></div>)}</div> : null}
      </div>
      {lookup.crm_exports.length ? <section className="card stack"><h3>CRM handoff history</h3>{lookup.crm_exports.map(item => <article className="list-item" key={item.id}><StatusBadge label={item.status} /><p>{String(item.result_json.message || (item.status === "completed" ? "Contact and associated research note saved." : "Review this operation before another attempt."))}</p>{item.external_object_id ? <p className="muted">HubSpot contact {item.external_object_id}</p> : null}</article>)}</section> : null}

      <div className="grid two">
        <section className="card stack">
          <div>
            <h3>Quick brief</h3>
            <span className="pill">Provider summary · not independently verified</span>
            <p className="muted">{lookup.quick_brief_json.summary}</p>
          </div>
          <div className="kpi-row">
            <div className="kpi">
              <span className="muted">{lookup.source_mode === "demo" ? "Demo contacts" : "Unverified"}</span>
              <strong>{lookup.source_mode === "demo" ? contactSummary?.demo ?? 0 : contactSummary?.unverified ?? 0}</strong>
            </div>
            <div className="kpi">
              <span className="muted">Provider-sourced</span>
              <strong>{contactSummary?.provider_sourced ?? 0}</strong>
            </div>
            <div className="kpi">
              <span className="muted">Inferred</span>
              <strong>{contactSummary?.inferred ?? 0}</strong>
            </div>
          </div>
          <div className="list">
            {(lookup.quick_brief_json.talking_points || []).map((point) => (
              <div className="list-item" key={point}>
                <p>{point}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="card stack">
          <div>
            <h3>Contacts</h3>
            <p className="muted">Provider-sourced means returned by the research provider, not independently verified. Inferred means a guess.</p>
          </div>
          <div className="list">
            {lookup.contacts.map((contact) => (
              <div className="list-item" key={contact.id}>
                <h4>{contact.kind}</h4>
                <p>{contact.value}</p>
                <div className="meta">
                  <StatusBadge label={contact.confidence_tier} />
                  <span className="pill">{contact.provider}</span>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      {lookup.findings.length ? <section className="card stack"><div><p className="eyebrow">INSPECT THE REASONING SOURCES</p><h3>Research findings</h3><p className="muted">Separate supported excerpts, unverified statements, and outreach hypotheses.</p></div><div className="grid two">{lookup.findings.map(finding => <EvidenceCard claim={finding} key={finding.id} />)}</div></section> : null}

      {lookup.quick_brief_json.recent_signals?.length ? <section className="card stack"><h3>Recent signals</h3><p className="muted">Provider-reported leads. Check the original source before using them.</p>{lookup.quick_brief_json.recent_signals.map(signal => <p className="list-item" key={signal}>{signal}</p>)}</section> : null}

      <div className="grid two">
        <section className="card stack">
          <h3>Sources</h3>
          <div className="list">
            {lookup.sources.map((source) => (
              <a className="list-item" href={source.url} key={source.id} rel="noreferrer" target="_blank">
                <h4>{source.title}</h4>
                <p className="muted">{source.snippet}</p>
                <div className="meta">
                  <span className="pill">{source.provider}</span>
                  <span className="pill">{source.credibility}</span>
                  {source.publisher ? <span className="pill">{source.publisher}</span> : null}
                </div>
                {source.retrieved_at ? <p className="muted">Retrieved {new Date(source.retrieved_at).toLocaleDateString()}{source.published_at ? ` · Published ${source.published_at}` : ""}</p> : null}
              </a>
            ))}
          </div>
        </section>
        <section className="card stack">
          <h3>Deep dossier</h3>
          {lookup.deep_dossier_json.headline ? (
            <>
              <p className="muted">{lookup.deep_dossier_json.headline}</p>
              <ModeNotice mode={lookup.deep_dossier_json.source_mode} />
              {(["career_timeline", "likely_priorities", "pain_points", "relationship_signals"] as const).map(section => lookup.deep_dossier_json[section]?.length ? <section key={section}><h4>{section.replaceAll("_", " ")}</h4>{lookup.deep_dossier_json[section]?.map((item, index) => <p className="list-item" key={index}>{item}</p>)}<p className="muted">Provider output; inspect matching claims below. Priorities and pain points are hypotheses.</p></section> : null)}
              {lookup.deep_dossier_json.claims?.map((claim, index) => <EvidenceCard claim={claim} key={index} />)}
              <div className="list">
                {(lookup.deep_dossier_json.recommended_outreach || []).map((item) => (
                  <div className="list-item" key={item}>
                    <p>{item}</p>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <p className="muted">Deep research has not been run yet for this lookup.</p>
          )}
        </section>
      </div>
      <section className="card stack"><p className="eyebrow">FROM RESEARCH TO CONVERSATION</p><h3>Prepare an opener</h3><p className="muted">Create an editable draft. Review names and every factual claim before sharing.</p><button className="btn secondary" onClick={() => setDraft(`Hi ${(person?.full_name || lookup.selected_text).split(" ")[0]},\n\nI’d like to learn more about your team${person?.company ? ` at ${person.company}` : ""} and its current priorities. Would a brief conversation be useful?`)}>Create starter draft</button>{draft ? <><label>Outreach draft<textarea className="outreach-draft" value={draft} onChange={event => setDraft(event.target.value)} /></label><button className="btn" onClick={async () => { try { await navigator.clipboard.writeText(draft); setCopied(true); setTimeout(() => setCopied(false), 1800); } catch { setError("Clipboard unavailable. Select and copy the draft manually."); } }}>{copied ? "Copied ✓" : "Copy draft"}</button></> : null}</section>
    </main>
  );
}

