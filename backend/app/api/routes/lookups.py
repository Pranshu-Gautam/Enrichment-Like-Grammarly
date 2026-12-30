from __future__ import annotations

from datetime import datetime, timezone, timedelta
from uuid import uuid4
from sqlalchemy import update

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from app.api.deps import get_current_user, get_db
from app.core.settings import get_settings
from app.models import CRMExport, Candidate, ContactMethod, Lookup, ResearchFinding, SourceDocument, User, Workspace
from app.services.hosts import allowed_page
from app.schemas import (
    CandidateRead,
    ContactMethodRead,
    CRMExportRead,
    ResearchFindingRead,
    SourceDocumentRead,
    DeepenResponse,
    HubSpotSyncRequest,
    HubSpotSyncResponse,
    LookupDetail,
    LookupListItem,
    ResolveRequest,
    ResolveResponse,
    StartLookupRequest,
)
from app.services.hubspot import sync_lookup_to_hubspot, export_preview, reconcile_exports
from sqlalchemy import func
from app.services.lookup_engine import resolve_lookup, run_quick_enrichment
from app.services.queue import enqueue_deep_research
from app.services.jobs import public_error
from app.services.evidence import match_claims
from app.services.trust import ResearchModeError, contact_tier, lookup_source_mode, require_matching_mode, source_mode


router = APIRouter(prefix="/lookups", tags=["lookups"])


def _get_lookup_for_user(session: Session, lookup_id: str, user: User) -> Lookup:
    lookup = session.get(Lookup, lookup_id)
    if not lookup or lookup.workspace_id != user.workspace_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lookup not found")
    timestamp = lookup.updated_at.replace(tzinfo=timezone.utc) if lookup.updated_at.tzinfo is None else lookup.updated_at
    if lookup.deep_status in {"queued", "running"} and datetime.now(timezone.utc) - timestamp > timedelta(minutes=6):
        session.execute(update(Lookup).where(Lookup.id == lookup.id, Lookup.deep_job_id == lookup.deep_job_id, Lookup.deep_status.in_(["queued", "running"])).values(deep_status="failed", deep_job_id=None, last_error="Research job expired. Retry to start a new job."))
        session.commit()
        session.refresh(lookup)
    return lookup


def _read_brief(lookup: Lookup, mode: str, contacts: list[ContactMethodRead]) -> dict:
    brief = dict(lookup.quick_brief_json or {})
    brief["source_mode"] = mode
    brief["contact_summary"] = {
        key.replace("-", "_"): sum(contact_tier(contact.confidence_tier, contact.provider, mode) == key for contact in contacts)
        for key in ("verified", "provider-sourced", "inferred", "unverified", "demo")
    }
    return brief


def _assemble_lookup_detail(session: Session, lookup: Lookup) -> LookupDetail:
    reconcile_exports(session, lookup)
    candidates = session.exec(select(Candidate).where(Candidate.lookup_id == lookup.id).order_by(Candidate.confidence.desc())).all()
    contacts = session.exec(select(ContactMethod).where(ContactMethod.lookup_id == lookup.id)).all()
    sources = session.exec(select(SourceDocument).where(SourceDocument.lookup_id == lookup.id)).all()
    findings = session.exec(select(ResearchFinding).where(ResearchFinding.lookup_id == lookup.id)).all()
    exports = session.exec(select(CRMExport).where(CRMExport.lookup_id == lookup.id)).all()
    mode = lookup_source_mode(session, lookup)
    contact_reads = [ContactMethodRead.model_validate(contact) for contact in contacts]
    for contact in contact_reads:
        contact.confidence_tier = contact_tier(contact.confidence_tier, contact.provider, mode)
    brief = _read_brief(lookup, mode, contact_reads)
    dossier = dict(lookup.deep_dossier_json or {})
    if dossier:
        dossier["source_mode"] = "demo" if mode == "demo" else source_mode(dossier.get("source_mode"))
    export_reads = [CRMExportRead.model_validate(export) for export in sorted(exports, key=lambda row: row.created_at)]
    claims = match_claims(brief.get("claims", []), sources, demo=mode == "demo")
    finding_reads = []
    for finding in findings:
        result = ResearchFindingRead.model_validate(finding)
        claim = next((claim for claim in claims if claim["detail"] == finding.detail), None)
        result.citations_json = [e["source_url"] for e in claim["evidence"]] if claim else []
        if claim:
            result = result.model_copy(update={key: claim[key] for key in ("evidence", "evidence_status", "is_hypothesis")})
        finding_reads.append(result)
    metadata = {item["url"]: item for item in [*brief.get("sources_metadata", []), *dossier.get("sources_metadata", [])]}
    source_reads = [SourceDocumentRead.model_validate(source).model_copy(update={key: metadata.get(source.url, {}).get(key) for key in ("publisher", "published_at", "retrieved_at")}) for source in sources]
    return LookupDetail(
        id=lookup.id,
        source_mode=mode,
        selected_text=lookup.selected_text,
        page_url=lookup.page_url,
        page_title=lookup.page_title,
        context_snippet=lookup.context_snippet,
        resolved_status=lookup.resolved_status,
        quick_status=lookup.quick_status,
        deep_status=lookup.deep_status,
        hubspot_status="demo" if export_reads and lookup.hubspot_status == "completed" and export_reads[-1].status == "demo" else lookup.hubspot_status,
        quick_brief_json=brief,
        deep_dossier_json=dossier,
        last_error=lookup.last_error,
        created_at=lookup.created_at,
        updated_at=lookup.updated_at,
        candidates=[CandidateRead.model_validate(candidate) for candidate in candidates],
        contacts=contact_reads,
        sources=source_reads,
        findings=finding_reads,
        crm_exports=export_reads,
    )


@router.post("/resolve", response_model=ResolveResponse)
def resolve(payload: ResolveRequest, session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ResolveResponse:
    workspace = session.exec(select(Workspace).where(Workspace.id == user.workspace_id).with_for_update()).one()
    since = datetime.now(timezone.utc) - timedelta(days=1)
    used = session.exec(select(func.count()).select_from(Lookup).where(Lookup.workspace_id == workspace.id, Lookup.created_at >= since)).one()
    if used >= get_settings().max_lookups_per_day:
        raise HTTPException(status_code=429, detail="Workspace daily lookup allowance reached. Try again later.")
    rules = workspace.settings_json.get("allowed_host_patterns", ["linkedin.com"])
    if not allowed_page(payload.page_url, rules):
        raise HTTPException(status_code=403, detail="This site is not enabled for your workspace. Add its hostname in Settings.")
    lookup = Lookup(
        workspace_id=user.workspace_id,
        user_id=user.id,
        selected_text=payload.selected_text,
        page_url=payload.page_url,
        page_title=payload.page_title,
        context_snippet=payload.context_snippet,
        resolved_status="running",
        quick_brief_json={"source_mode": get_settings().research_mode},
    )
    session.add(lookup)
    session.commit()
    session.refresh(lookup)
    try:
        candidates, auto_selected = resolve_lookup(session, lookup)
    except Exception as exc:
        lookup.resolved_status = "failed"
        lookup.last_error = public_error(exc)
        lookup.updated_at = datetime.now(timezone.utc)
        session.add(lookup)
        session.commit()
        raise HTTPException(status_code=exc.status_code if isinstance(exc, ResearchModeError) else status.HTTP_502_BAD_GATEWAY, detail=public_error(exc)) from exc
    selected = next((candidate for candidate in candidates if candidate.is_selected), None)
    return ResolveResponse(
        lookup_id=lookup.id,
        source_mode=lookup_source_mode(session, lookup),
        auto_selected=auto_selected,
        selected_candidate=CandidateRead.model_validate(selected) if selected else None,
        candidates=[CandidateRead.model_validate(candidate) for candidate in candidates],
    )


@router.post("", response_model=LookupDetail)
def create_lookup(payload: StartLookupRequest, session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> LookupDetail:
    lookup = _get_lookup_for_user(session, payload.lookup_id, user)
    try:
        require_matching_mode(session, lookup, get_settings().research_mode)
    except ResearchModeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    candidates = session.exec(select(Candidate).where(Candidate.lookup_id == lookup.id)).all()
    if not candidates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lookup must be resolved before enrichment")
    candidate = None
    if payload.candidate_id:
        candidate = session.get(Candidate, payload.candidate_id)
        if candidate and candidate.lookup_id != lookup.id:
            candidate = None
    if not candidate and lookup.selected_candidate_id:
        candidate = session.get(Candidate, lookup.selected_candidate_id)
    if not candidate:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Candidate selection required")
    lookup.quick_status = "running"
    lookup.updated_at = datetime.now(timezone.utc)
    session.add(lookup)
    session.commit()
    session.refresh(lookup)
    try:
        run_quick_enrichment(session, lookup, candidate)
    except Exception as exc:
        lookup.quick_status = "failed"
        lookup.last_error = public_error(exc)
        lookup.updated_at = datetime.now(timezone.utc)
        session.add(lookup)
        session.commit()
        raise HTTPException(status_code=exc.status_code if isinstance(exc, ResearchModeError) else status.HTTP_502_BAD_GATEWAY, detail=public_error(exc)) from exc
    refreshed = _get_lookup_for_user(session, lookup.id, user)
    return _assemble_lookup_detail(session, refreshed)


@router.get("", response_model=list[LookupListItem])
def list_lookups(q: str = "", offset: int = 0, limit: int = 30, session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[LookupListItem]:
    if offset < 0 or not 1 <= limit <= 100 or len(q) > 160:
        raise HTTPException(status_code=422, detail="Invalid search or pagination parameters")
    query = select(Lookup).where(Lookup.workspace_id == user.workspace_id)
    if q.strip():
        query = query.where(Lookup.selected_text.contains(q.strip(), autoescape=True))
    lookups = session.exec(
        query.order_by(Lookup.updated_at.desc()).offset(offset).limit(limit)
    ).all()
    results = []
    for lookup in lookups:
        item = LookupListItem.model_validate(lookup)
        item.source_mode = lookup_source_mode(session, lookup)
        contacts = session.exec(select(ContactMethod).where(ContactMethod.lookup_id == lookup.id)).all()
        item.quick_brief_json = _read_brief(lookup, item.source_mode, [ContactMethodRead.model_validate(contact) for contact in contacts])
        exports = session.exec(select(CRMExport).where(CRMExport.lookup_id == lookup.id).order_by(CRMExport.created_at.desc())).first()
        if exports and item.hubspot_status == "completed":
            item.hubspot_status = CRMExportRead.model_validate(exports).status
        results.append(item)
    return results


@router.get("/{lookup_id}", response_model=LookupDetail)
def get_lookup(lookup_id: str, session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> LookupDetail:
    lookup = _get_lookup_for_user(session, lookup_id, user)
    return _assemble_lookup_detail(session, lookup)


@router.post("/{lookup_id}/deepen", response_model=DeepenResponse)
def deepen_lookup(lookup_id: str, session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DeepenResponse:
    lookup = _get_lookup_for_user(session, lookup_id, user)
    if not lookup.selected_candidate_id or lookup.quick_status != "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quick enrichment must finish first")
    try:
        require_matching_mode(session, lookup, get_settings().research_mode)
    except ResearchModeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    if lookup.deep_status in {"queued", "running"}:
        return DeepenResponse(lookup_id=lookup.id, deep_status=lookup.deep_status, job_mode="queued")
    job_id = str(uuid4())
    changed = session.execute(update(Lookup).where(Lookup.id == lookup.id, ~Lookup.deep_status.in_(["queued", "running"])).values(deep_status="queued", deep_job_id=job_id, last_error=None, updated_at=datetime.now(timezone.utc)))
    session.commit()
    session.refresh(lookup)
    if not changed.rowcount:
        return DeepenResponse(lookup_id=lookup.id, deep_status=lookup.deep_status, job_mode="queued")
    try:
        status_value = enqueue_deep_research(lookup.id, job_id, (lookup.quick_brief_json or {}).get("version"))
    except Exception:
        session.execute(update(Lookup).where(Lookup.id == lookup.id, Lookup.deep_job_id == job_id).values(deep_status="failed", last_error="Research queue unavailable. Please retry."))
        session.commit()
        raise HTTPException(status_code=503, detail="Research queue unavailable. Please retry.") from None
    session.refresh(lookup)
    lookup = _get_lookup_for_user(session, lookup.id, user)
    return DeepenResponse(lookup_id=lookup.id, deep_status=lookup.deep_status, job_mode=status_value)


@router.post("/{lookup_id}/hubspot-sync", response_model=HubSpotSyncResponse)
def hubspot_sync(
    lookup_id: str,
    payload: HubSpotSyncRequest,
    session: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> HubSpotSyncResponse:
    lookup = _get_lookup_for_user(session, lookup_id, user)
    if lookup.quick_status != "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quick enrichment must complete before sync")
    try:
        result = sync_lookup_to_hubspot(session, lookup, include_inferred=payload.include_inferred, contact_id=payload.contact_id)
    except ResearchModeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    export = result["export"]
    refreshed = _get_lookup_for_user(session, lookup_id, user)
    return HubSpotSyncResponse(export=export, lookup_status=refreshed.hubspot_status)


@router.get("/{lookup_id}/hubspot-preview")
def hubspot_preview(lookup_id: str, include_inferred: bool = False, contact_id: str | None = None, session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    lookup = _get_lookup_for_user(session, lookup_id, user)
    if lookup.quick_status != "completed":
        raise HTTPException(status_code=400, detail="Quick research must complete before preview.")
    try:
        return export_preview(session, lookup, include_inferred, contact_id)
    except ResearchModeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None


@router.delete("/{lookup_id}", status_code=204)
def delete_lookup(lookup_id: str, session: Session = Depends(get_db), user: User = Depends(get_current_user)):
    lookup = _get_lookup_for_user(session, lookup_id, user)
    lookup.selected_candidate_id = None
    lookup.deep_job_id = None
    session.add(lookup)
    session.flush()
    for model in (CRMExport, ResearchFinding, ContactMethod, SourceDocument, Candidate):
        for record in session.exec(select(model).where(model.lookup_id == lookup.id)).all():
            session.delete(record)
    session.delete(lookup)
    session.commit()
