from __future__ import annotations

from datetime import datetime, timezone

from sqlmodel import Session, select

from app.models import CRMExport, Candidate, ContactMethod, Lookup, ResearchFinding, SourceDocument
from app.services.providers import ContactSeed, ResearchProvider, SourceSeed


provider = ResearchProvider()


def resolve_lookup(session: Session, lookup: Lookup) -> tuple[list[Candidate], bool]:
    seeds = provider.resolve_candidates(lookup.selected_text, lookup.page_url, lookup.page_title, lookup.context_snippet)
    candidates: list[Candidate] = []
    for index, seed in enumerate(seeds):
        candidate = Candidate(
            lookup_id=lookup.id,
            full_name=seed.full_name,
            role=seed.role,
            company=seed.company,
            linkedin_url=seed.linkedin_url,
            summary=seed.summary,
            confidence=seed.confidence,
            is_selected=index == 0 and len(seeds) == 1,
            provider=seed.provider,
        )
        session.add(candidate)
        candidates.append(candidate)
    lookup.resolved_status = "resolved"
    auto_selected = len(seeds) == 1 or (seeds and seeds[0].confidence >= 0.86 and (len(seeds) == 1 or seeds[0].confidence - seeds[1].confidence > 0.15))
    if auto_selected and candidates:
        candidates[0].is_selected = True
        lookup.selected_candidate_id = candidates[0].id
    lookup.updated_at = datetime.now(timezone.utc)
    session.add(lookup)
    session.commit()
    for candidate in candidates:
        session.refresh(candidate)
    session.refresh(lookup)
    return candidates, auto_selected


def _clear_existing_research(session: Session, lookup_id: str) -> None:
    for model in (SourceDocument, ContactMethod, ResearchFinding):
        records = session.exec(select(model).where(model.lookup_id == lookup_id)).all()
        for record in records:
            session.delete(record)


def run_quick_enrichment(session: Session, lookup: Lookup, candidate: Candidate) -> Lookup:
    _clear_existing_research(session, lookup.id)
    sources = provider.search_sources(candidate.full_name, candidate.company or "", lookup.page_url)
    contacts = provider.enrich_contacts(candidate.full_name, candidate.company or "", lookup.page_url)
    findings = build_quick_findings(candidate, sources, contacts)
    for source in sources:
        session.add(
            SourceDocument(
                lookup_id=lookup.id,
                title=source.title,
                url=source.url,
                snippet=source.snippet,
                source_type=source.source_type,
                provider=source.provider,
                credibility=source.credibility,
            )
        )
    for contact in contacts:
        session.add(
            ContactMethod(
                lookup_id=lookup.id,
                kind=contact.kind,
                value=contact.value,
                confidence_tier=contact.confidence_tier,
                provider=contact.provider,
                source_url=contact.source_url,
                notes=contact.notes,
            )
        )
    for finding in findings:
        session.add(
            ResearchFinding(
                lookup_id=lookup.id,
                category=finding["category"],
                title=finding["title"],
                detail=finding["detail"],
                citations_json=finding["citations_json"],
            )
        )
    lookup.quick_brief_json = build_quick_brief(candidate, sources, contacts, findings)
    lookup.quick_status = "completed"
    lookup.selected_candidate_id = candidate.id
    lookup.updated_at = datetime.now(timezone.utc)
    session.add(lookup)
    session.commit()
    session.refresh(lookup)
    return lookup


def build_quick_findings(candidate: Candidate, sources: list[SourceSeed], contacts: list[ContactSeed]) -> list[dict[str, object]]:
    citation_urls = [source.url for source in sources[:2]]
    return [
        {
            "category": "role",
            "title": "Current role context",
            "detail": f"{candidate.full_name} appears aligned with {candidate.role or 'sales'} responsibilities at {candidate.company or 'the current company context'}.",
            "citations_json": citation_urls,
        },
        {
            "category": "outreach",
            "title": "Suggested opener",
            "detail": f"Open with {candidate.company}'s current growth motion and tie the message to {candidate.role or 'their team'} priorities.",
            "citations_json": citation_urls,
        },
        {
            "category": "contact",
            "title": "Contact coverage",
            "detail": f"Collected {len(contacts)} contact points across verified, provider-sourced, and inferred tiers.",
            "citations_json": [contact.source_url for contact in contacts if contact.source_url][:2],
        },
    ]


def build_quick_brief(
    candidate: Candidate,
    sources: list[SourceSeed],
    contacts: list[ContactSeed],
    findings: list[dict[str, object]],
) -> dict[str, object]:
    return {
        "summary": f"{candidate.full_name} is the current best match for this lookup, likely working as {candidate.role or 'a prospect'} at {candidate.company or 'the company in context'}.",
        "person": {
            "full_name": candidate.full_name,
            "role": candidate.role,
            "company": candidate.company,
            "linkedin_url": candidate.linkedin_url,
        },
        "recent_signals": [source.title for source in sources[:3]],
        "talking_points": [finding["detail"] for finding in findings],
        "source_mode": "synthetic" if all(source.provider == "synthetic" for source in sources) else "live",
        "contact_summary": {
            "verified": len([contact for contact in contacts if contact.confidence_tier == "verified"]),
            "provider_sourced": len([contact for contact in contacts if contact.confidence_tier == "provider-sourced"]),
            "inferred": len([contact for contact in contacts if contact.confidence_tier == "inferred"]),
        },
    }


def run_deep_enrichment(session: Session, lookup: Lookup) -> Lookup:
    candidate = session.get(Candidate, lookup.selected_candidate_id) if lookup.selected_candidate_id else None
    if not candidate:
        raise ValueError("Lookup has no selected candidate")
    source_docs = session.exec(select(SourceDocument).where(SourceDocument.lookup_id == lookup.id)).all()
    contacts = session.exec(select(ContactMethod).where(ContactMethod.lookup_id == lookup.id)).all()
    dossier = {
        "headline": f"Dossier for {candidate.full_name}",
        "career_timeline": [
            f"Current known context: {candidate.role or 'Prospect'} at {candidate.company or 'Unknown Company'}.",
            "Prior roles require live provider expansion or manual validation in production.",
        ],
        "likely_priorities": [
            f"Improve outcomes for the {candidate.role or 'go-to-market'} function.",
            "Reduce manual prospecting and improve conversion quality.",
            "Support revenue execution with better contact coverage and relevance.",
        ],
        "pain_points": [
            "Fragmented prospect research across multiple tabs.",
            "Low-confidence contact data and unclear source provenance.",
            "Slow handoff from enrichment to CRM action.",
        ],
        "relationship_signals": [doc.title for doc in source_docs[:4]],
        "recommended_outreach": [
            f"Reference {candidate.company} directly and tie the opener to {candidate.role or 'their'} revenue priorities.",
            "Offer to reduce lookup-to-CRM time with source-backed research.",
            "Use verified or provider-sourced contact routes before inferred patterns.",
        ],
        "contact_strategy": {
            "primary": [contact.value for contact in contacts if contact.confidence_tier in {"verified", "provider-sourced"}][:3],
            "fallback": [contact.value for contact in contacts if contact.confidence_tier == "inferred"][:2],
        },
    }
    lookup.deep_dossier_json = dossier
    lookup.deep_status = "completed"
    lookup.updated_at = datetime.now(timezone.utc)
    session.add(lookup)
    session.commit()
    session.refresh(lookup)
    return lookup


def create_hubspot_export(session: Session, lookup: Lookup, payload: dict[str, object], result: dict[str, object], status: str) -> CRMExport:
    export = CRMExport(
        lookup_id=lookup.id,
        status=status,
        payload_json=payload,
        result_json=result,
        external_object_id=result.get("id") if isinstance(result.get("id"), str) else None,
    )
    lookup.hubspot_status = status
    lookup.updated_at = datetime.now(timezone.utc)
    session.add(export)
    session.add(lookup)
    session.commit()
    session.refresh(export)
    return export
