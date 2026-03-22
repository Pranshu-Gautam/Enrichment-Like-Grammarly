from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from app.api.deps import get_current_user, get_db
from app.models import CRMExport, Candidate, ContactMethod, Lookup, ResearchFinding, SourceDocument, User
from app.schemas import (
    CandidateRead,
    DeepenResponse,
    HubSpotSyncRequest,
    HubSpotSyncResponse,
    LookupDetail,
    LookupListItem,
    ResolveRequest,
    ResolveResponse,
    StartLookupRequest,
)
from app.services.hubspot import sync_lookup_to_hubspot
from app.services.lookup_engine import resolve_lookup, run_quick_enrichment
from app.services.queue import enqueue_deep_research


router = APIRouter(prefix="/lookups", tags=["lookups"])


def _get_lookup_for_user(session: Session, lookup_id: str, user: User) -> Lookup:
    lookup = session.get(Lookup, lookup_id)
    if not lookup or lookup.workspace_id != user.workspace_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lookup not found")
    return lookup


def _assemble_lookup_detail(session: Session, lookup: Lookup) -> LookupDetail:
    candidates = session.exec(select(Candidate).where(Candidate.lookup_id == lookup.id).order_by(Candidate.confidence.desc())).all()
    contacts = session.exec(select(ContactMethod).where(ContactMethod.lookup_id == lookup.id)).all()
    sources = session.exec(select(SourceDocument).where(SourceDocument.lookup_id == lookup.id)).all()
    findings = session.exec(select(ResearchFinding).where(ResearchFinding.lookup_id == lookup.id)).all()
    exports = session.exec(select(CRMExport).where(CRMExport.lookup_id == lookup.id)).all()
    return LookupDetail(
        id=lookup.id,
        selected_text=lookup.selected_text,
        page_url=lookup.page_url,
        page_title=lookup.page_title,
        context_snippet=lookup.context_snippet,
        resolved_status=lookup.resolved_status,
        quick_status=lookup.quick_status,
        deep_status=lookup.deep_status,
        hubspot_status=lookup.hubspot_status,
        quick_brief_json=lookup.quick_brief_json,
        deep_dossier_json=lookup.deep_dossier_json,
        last_error=lookup.last_error,
        created_at=lookup.created_at,
        updated_at=lookup.updated_at,
        candidates=[CandidateRead.model_validate(candidate) for candidate in candidates],
        contacts=contacts,
        sources=sources,
        findings=findings,
        crm_exports=exports,
    )


@router.post("/resolve", response_model=ResolveResponse)
def resolve(payload: ResolveRequest, session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ResolveResponse:
    lookup = Lookup(
        workspace_id=user.workspace_id,
        user_id=user.id,
        selected_text=payload.selected_text,
        page_url=payload.page_url,
        page_title=payload.page_title,
        context_snippet=payload.context_snippet,
        resolved_status="running",
    )
    session.add(lookup)
    session.commit()
    session.refresh(lookup)
    try:
        candidates, auto_selected = resolve_lookup(session, lookup)
    except Exception as exc:
        lookup.resolved_status = "failed"
        lookup.last_error = str(exc)
        lookup.updated_at = datetime.now(timezone.utc)
        session.add(lookup)
        session.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    selected = next((candidate for candidate in candidates if candidate.is_selected), None)
    return ResolveResponse(
        lookup_id=lookup.id,
        auto_selected=auto_selected,
        selected_candidate=CandidateRead.model_validate(selected) if selected else None,
        candidates=[CandidateRead.model_validate(candidate) for candidate in candidates],
    )


@router.post("", response_model=LookupDetail)
def create_lookup(payload: StartLookupRequest, session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> LookupDetail:
    lookup = _get_lookup_for_user(session, payload.lookup_id, user)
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
    for item in candidates:
        item.is_selected = item.id == candidate.id
        session.add(item)
    lookup.selected_candidate_id = candidate.id
    lookup.quick_status = "running"
    lookup.updated_at = datetime.now(timezone.utc)
    session.add(lookup)
    session.commit()
    session.refresh(lookup)
    try:
        run_quick_enrichment(session, lookup, candidate)
    except Exception as exc:
        lookup.quick_status = "failed"
        lookup.last_error = str(exc)
        lookup.updated_at = datetime.now(timezone.utc)
        session.add(lookup)
        session.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    refreshed = _get_lookup_for_user(session, lookup.id, user)
    return _assemble_lookup_detail(session, refreshed)


@router.get("", response_model=list[LookupListItem])
def list_lookups(session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[LookupListItem]:
    lookups = session.exec(
        select(Lookup).where(Lookup.workspace_id == user.workspace_id).order_by(Lookup.updated_at.desc())
    ).all()
    return [LookupListItem.model_validate(lookup) for lookup in lookups]


@router.get("/{lookup_id}", response_model=LookupDetail)
def get_lookup(lookup_id: str, session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> LookupDetail:
    lookup = _get_lookup_for_user(session, lookup_id, user)
    return _assemble_lookup_detail(session, lookup)


@router.post("/{lookup_id}/deepen", response_model=DeepenResponse)
def deepen_lookup(lookup_id: str, session: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DeepenResponse:
    lookup = _get_lookup_for_user(session, lookup_id, user)
    if not lookup.selected_candidate_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quick enrichment must finish first")
    lookup.deep_status = "queued"
    lookup.updated_at = datetime.now(timezone.utc)
    session.add(lookup)
    session.commit()
    status_value, job_id = enqueue_deep_research(lookup.id)
    lookup = _get_lookup_for_user(session, lookup.id, user)
    lookup.deep_job_id = job_id
    if status_value == "completed":
        lookup.deep_status = "completed"
    session.add(lookup)
    session.commit()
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
    result = sync_lookup_to_hubspot(session, lookup, include_inferred=payload.include_inferred)
    export = result["export"]
    refreshed = _get_lookup_for_user(session, lookup_id, user)
    return HubSpotSyncResponse(export=export, lookup_status=refreshed.hubspot_status)
