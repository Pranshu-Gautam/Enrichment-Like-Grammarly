from __future__ import annotations

from datetime import datetime, timezone, timedelta
from html import escape
from typing import Any
from uuid import NAMESPACE_URL, uuid5
import json

import httpx
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.settings import get_settings
from app.models import ContactMethod, Lookup, CRMExport, Workspace
from app.services.integrations import workspace_token
from app.services.trust import ResearchModeError, contact_tier, lookup_source_mode


def reconcile_exports(session: Session, lookup: Lookup) -> None:
    pending = session.exec(select(CRMExport).where(CRMExport.lookup_id == lookup.id, CRMExport.status == "running")).all()
    for export in pending:
        updated = export.updated_at.replace(tzinfo=timezone.utc) if export.updated_at.tzinfo is None else export.updated_at
        if datetime.now(timezone.utc) - updated > timedelta(minutes=3):
            export.status = "needs_review"
            export.result_json = {**export.result_json, "message": "CRM operation was interrupted. Inspect HubSpot before another attempt; automatic replay is blocked."}
            if export.payload_json.get("research_version") == (lookup.quick_brief_json or {}).get("version"):
                lookup.hubspot_status = "needs_review"
            session.add(export)
            session.add(lookup)
    session.commit()


def export_preview(session: Session, lookup: Lookup, include_inferred: bool = False, contact_id: str | None = None) -> dict[str, Any]:
    mode = lookup_source_mode(session, lookup)
    if mode == "unknown":
        raise ResearchModeError("Research mode is unknown. Run a new lookup before syncing.")
    workspace = session.get(Workspace, lookup.workspace_id)
    if include_inferred and not workspace.settings_json.get("sync_inferred_contacts", False):
        raise ResearchModeError("Workspace policy does not allow inferred contacts in CRM exports.", 403)
    tiers = {"provider-sourced"} | ({"inferred"} if include_inferred else set())
    contacts = session.exec(select(ContactMethod).where(ContactMethod.lookup_id == lookup.id)).all()
    chosen = [contact for contact in contacts if contact_tier(contact.confidence_tier, contact.provider, mode) in tiers]
    brief = lookup.quick_brief_json or {}
    person = brief.get("person", {})
    name = str(person.get("full_name") or "").split()
    properties = {
        "email": next((c.value for c in chosen if c.kind == "email"), ""),
        "firstname": name[0] if name else "", "lastname": " ".join(name[1:]),
        "jobtitle": person.get("role") or "", "company": person.get("company") or "",
        "website": next((c.value for c in chosen if c.kind == "website"), ""),
    }
    owner = workspace.settings_json.get("hubspot_default_owner")
    if owner:
        properties["hubspot_owner_id"] = owner
    return {
        "properties": properties,
        "notes": {"summary": brief.get("summary", ""), "talking_points": brief.get("talking_points", []), "source_mode": mode},
        "contact_id": contact_id,
        "preview_only": mode == "demo" or get_settings().research_mode == "demo",
        "requires_contact_id": not properties["email"] and not contact_id,
        "destination": "This workspace's HubSpot connection",
        "research_version": brief.get("version"),
    }


def sync_lookup_to_hubspot(session: Session, lookup: Lookup, include_inferred: bool = False, contact_id: str | None = None) -> dict[str, Any]:
    reconcile_exports(session, lookup)
    payload = export_preview(session, lookup, include_inferred, contact_id)
    token = "" if payload["preview_only"] else workspace_token(session, lookup.workspace_id)
    operation = str(uuid5(NAMESPACE_URL, json.dumps([lookup.id, lookup.quick_brief_json.get("version"), payload], sort_keys=True)))
    existing = session.get(CRMExport, operation)
    if existing:
        return {"export": existing, "status": existing.status}
    export = CRMExport(id=operation, lookup_id=lookup.id, status="running", payload_json=payload)
    session.add(export)
    lookup.hubspot_status = "running"
    session.add(lookup)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = session.get(CRMExport, operation)
        return {"export": existing, "status": existing.status}
    if payload["preview_only"]:
        export.status = "demo"
        export.result_json = {"message": "Demo preview only. No data was sent to HubSpot."}
    elif payload["requires_contact_id"]:
        export.status = "needs_review"
        export.result_json = {"message": "No eligible email is available. Provide an existing HubSpot contact ID to attach the research note. No data was sent."}
    else:
        try:
            contact = {"id": contact_id} if contact_id else _upsert_hubspot_contact(token, payload)
            if not contact.get("id"):
                raise ValueError("Missing contact ID")
            export.external_object_id = str(contact["id"])
            export.result_json = {"contact_id": export.external_object_id}
            # Persist the contact ID before attempting the associated note.
            session.add(export)
            session.commit()
            note = _create_hubspot_note(token, export.external_object_id, payload)
            export.result_json = {**export.result_json, "note_id": str(note["id"])}
            export.status = "completed"
        except (httpx.HTTPError, ValueError, KeyError):
            export.status = "partial" if export.external_object_id else "needs_review"
            export.result_json = {**export.result_json, "message": "CRM operation needs review. Verify HubSpot before retrying; automatic replay is blocked to prevent duplicates."}
    lookup.hubspot_status = export.status
    lookup.updated_at = datetime.now(timezone.utc)
    export.updated_at = lookup.updated_at
    session.add(export)
    session.add(lookup)
    session.commit()
    session.refresh(export)
    return {"export": export, "status": export.status}


def _upsert_hubspot_contact(access_token: str, payload: dict[str, Any]) -> dict[str, Any]:
    properties = {key: value for key, value in payload["properties"].items() if value}
    email = properties["email"]
    headers = {"Authorization": f"Bearer {access_token}"}
    with httpx.Client(timeout=15) as client:
        response = client.post("https://api.hubapi.com/crm/v3/objects/contacts/search", headers=headers, json={
            "filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}], "limit": 1,
        })
        response.raise_for_status()
        matches = response.json().get("results", [])
        if matches:
            response = client.patch(f"https://api.hubapi.com/crm/v3/objects/contacts/{matches[0]['id']}", headers=headers, json={"properties": properties})
        else:
            response = client.post("https://api.hubapi.com/crm/v3/objects/contacts", headers=headers, json={"properties": properties})
        response.raise_for_status()
        return response.json()


def _create_hubspot_note(token: str, contact_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    notes = payload["notes"]
    body = "<p>Research brief (provider output; review before use)</p><p>" + escape(str(notes["summary"])) + "</p>"
    body += "".join(f"<p>{escape(str(point))}</p>" for point in notes.get("talking_points", []))
    with httpx.Client(timeout=15) as client:
        response = client.post("https://api.hubapi.com/crm/v3/objects/notes", headers={"Authorization": f"Bearer {token}"}, json={
            "properties": {"hs_timestamp": datetime.now(timezone.utc).isoformat(), "hs_note_body": body},
            "associations": [{"to": {"id": contact_id}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 202}]}],
        })
        response.raise_for_status()
        return response.json()
