import type { EvidenceClaim } from "../lib/api";

function safeLink(url: string) { return /^https?:\/\//i.test(url) ? url : "#"; }

export function EvidenceCard({ claim }: { claim: EvidenceClaim }) {
  const label = claim.evidence_status === "source_matched" ? "Snippet matched" : claim.evidence_status === "demo" ? "Demo example" : claim.is_hypothesis ? "Outreach hypothesis" : "Not evidenced";
  return <article className="evidence-card"><div className="actions"><span className="pill">{claim.category.replaceAll("_", " ")}</span><span className="status neutral">{label}</span></div><h4>{claim.title}</h4><p>{claim.detail}</p>{claim.evidence?.length ? <details><summary>Inspect evidence ({claim.evidence.length})</summary>{claim.evidence.map((e, index) => <blockquote key={index}><p>“{e.quote}”</p><a href={safeLink(e.source_url)} target="_blank" rel="noreferrer">{e.source_url} ↗</a></blockquote>)}<p className="muted">The excerpt matches a retrieved snippet. This does not independently verify the claim.</p></details> : <p className="muted">No matching source excerpt is available for this statement.</p>}</article>;
}
