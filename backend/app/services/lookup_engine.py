from __future__ import annotations

from datetime import datetime, timezone

from sqlmodel import Session, select

from app.models import CRMExport, Candidate, ContactMethod, Lookup, ResearchFinding, SourceDocument
from app.services.providers import ResearchProvider
from app.services.trust import require_matching_mode
from app.services.evidence import source_metadata
from uuid import uuid4
from sqlalchemy import update


provider = ResearchProvider()


def resolve_lookup(session: Session, lookup: Lookup) -> tuple[list[Candidate], bool]:
    seeds = provider.resolve_candidates(lookup.selected_text, lookup.page_url, lookup.page_title, lookup.context_snippet)
    seeds.sort(key=lambda seed: seed.confidence, reverse=True)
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
            is_selected=False,
            provider=seed.provider,
        )
        session.add(candidate)
        candidates.append(candidate)
    session.flush()
    lookup.quick_brief_json = {"source_mode": provider.settings.research_mode}
    lookup.resolved_status = "resolved" if seeds else "no_matches"
    auto_selected = bool(seeds and seeds[0].confidence >= 0.86 and (len(seeds) == 1 or seeds[0].confidence - seeds[1].confidence > 0.15))
    if auto_selected and candidates:
        candidates[0].is_selected = True
        lookup.selected_candidate_id = candidates[0].id
    lookup.last_error = None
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


def _store_sources(session: Session, lookup_id: str, sources: list[object], existing_urls: set[str] | None = None) -> None:
    seen_urls = set(existing_urls or set())
    for source in sources:
        if getattr(source, "url", "") in seen_urls:
            continue
        seen_urls.add(getattr(source, "url", ""))
        session.add(
            SourceDocument(
                lookup_id=lookup_id,
                title=source.title,
                url=source.url,
                snippet=source.snippet,
                source_type=source.source_type,
                provider=source.provider,
                credibility=source.credibility,
            )
        )


def run_quick_enrichment(session: Session, lookup: Lookup, candidate: Candidate) -> Lookup:
    require_matching_mode(session, lookup, provider.settings.research_mode)
    quick = provider.build_quick_research(
        candidate.full_name,
        candidate.role or "",
        candidate.company or "",
        candidate.linkedin_url or "",
        lookup.page_url,
        lookup.page_title,
        lookup.context_snippet,
    )
    _clear_existing_research(session, lookup.id)
    for item in session.exec(select(Candidate).where(Candidate.lookup_id == lookup.id)).all():
        item.is_selected = item.id == candidate.id
        session.add(item)
    candidate.role = quick.role or candidate.role
    candidate.company = quick.company or candidate.company
    candidate.linkedin_url = quick.linkedin_url or candidate.linkedin_url
    session.add(candidate)
    _store_sources(session, lookup.id, quick.sources)
    for contact in quick.contacts:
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
    for finding in quick.findings:
        session.add(
            ResearchFinding(
                lookup_id=lookup.id,
                category=finding["category"],
                title=finding["title"],
                detail=finding["detail"],
                citations_json=finding["citations_json"],
            )
        )
    lookup.quick_brief_json = {
        "version": str(uuid4()),
        "claims": quick.findings,
        "sources_metadata": source_metadata(quick.sources),
        "summary": quick.summary,
        "person": {
            "full_name": candidate.full_name,
            "role": quick.role or candidate.role,
            "company": quick.company or candidate.company,
            "linkedin_url": quick.linkedin_url or candidate.linkedin_url,
        },
        "recent_signals": quick.recent_signals,
        "talking_points": quick.talking_points,
        "source_mode": quick.source_mode,
        "contact_summary": {
            "verified": len([contact for contact in quick.contacts if contact.confidence_tier == "verified"]),
            "provider_sourced": len([contact for contact in quick.contacts if contact.confidence_tier == "provider-sourced"]),
            "inferred": len([contact for contact in quick.contacts if contact.confidence_tier == "inferred"]),
            "unverified": len([contact for contact in quick.contacts if contact.confidence_tier == "unverified"]),
            "demo": len([contact for contact in quick.contacts if contact.confidence_tier == "demo"]),
        },
    }
    lookup.quick_status = "completed"
    lookup.deep_dossier_json = {}
    lookup.deep_status = "not_started"
    lookup.deep_job_id = None
    lookup.hubspot_status = "not_started"
    lookup.last_error = None
    lookup.selected_candidate_id = candidate.id
    lookup.updated_at = datetime.now(timezone.utc)
    session.add(lookup)
    session.commit()
    session.refresh(lookup)
    return lookup


def run_deep_enrichment(session: Session, lookup: Lookup, expected_job_id: str | None = None, expected_version: str | None = None) -> Lookup:
    require_matching_mode(session, lookup, provider.settings.research_mode)
    candidate = session.get(Candidate, lookup.selected_candidate_id) if lookup.selected_candidate_id else None
    if not candidate:
        raise ValueError("Lookup has no selected candidate")
    contacts = session.exec(select(ContactMethod).where(ContactMethod.lookup_id == lookup.id)).all()
    deep = provider.build_deep_research(
        candidate.full_name,
        candidate.role or "",
        candidate.company or "",
        candidate.linkedin_url or "",
        lookup.page_url,
        lookup.page_title,
        lookup.context_snippet,
        str((lookup.quick_brief_json or {}).get("summary") or ""),
        contacts,
    )
    session.refresh(lookup)
    if expected_job_id and (lookup.deep_job_id != expected_job_id or (lookup.quick_brief_json or {}).get("version") != expected_version):
        return lookup
    dossier = {**deep.dossier, "sources_metadata": source_metadata(deep.sources)}
    if expected_job_id:
        changed = session.execute(update(Lookup).where(
            Lookup.id == lookup.id, Lookup.deep_job_id == expected_job_id,
            Lookup.deep_status == "running",
            Lookup.quick_brief_json["version"].as_string() == expected_version,
        ).values(deep_dossier_json=dossier, deep_status="completed", last_error=None, updated_at=datetime.now(timezone.utc)))
        if not changed.rowcount:
            session.rollback()
            session.refresh(lookup)
            return lookup
    existing_urls = {source.url for source in session.exec(select(SourceDocument).where(SourceDocument.lookup_id == lookup.id)).all()}
    _store_sources(session, lookup.id, deep.sources, existing_urls=existing_urls)
    lookup.deep_dossier_json = dossier
    lookup.deep_status = "completed"
    lookup.last_error = None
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
