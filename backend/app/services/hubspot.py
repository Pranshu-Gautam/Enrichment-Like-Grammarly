from __future__ import annotations

from typing import Any

import httpx
from sqlmodel import Session, select

from app.core.settings import get_settings
from app.models import ContactMethod, Lookup
from app.services.lookup_engine import create_hubspot_export
from app.services.trust import ResearchModeError, contact_tier, lookup_source_mode


def sync_lookup_to_hubspot(session: Session, lookup: Lookup, include_inferred: bool = False) -> dict[str, Any]:
    settings = get_settings()
    mode = lookup_source_mode(session, lookup)
    if mode == "unknown":
        raise ResearchModeError("Research mode is unknown. Run a new lookup before syncing.")
    preview = mode == "demo" or settings.research_mode == "demo"
    if not preview and not settings.hubspot_access_token:
        raise ResearchModeError("Live HubSpot sync requires HUBSPOT_ACCESS_TOKEN. No data was sent.", 503)
    contacts = session.exec(select(ContactMethod).where(ContactMethod.lookup_id == lookup.id)).all()
    allowed_tiers = {"verified", "provider-sourced"}
    if include_inferred:
        allowed_tiers.add("inferred")
    chosen_contacts = [contact for contact in contacts if contact_tier(contact.confidence_tier, contact.provider, mode) in allowed_tiers]
    quick_brief = lookup.quick_brief_json or {}
    person = quick_brief.get("person", {})
    payload = {
        "properties": {
            "email": next((contact.value for contact in chosen_contacts if contact.kind == "email"), ""),
            "firstname": (person.get("full_name", "").split() or [""])[0],
            "lastname": " ".join((person.get("full_name", "").split() or ["", ""])[1:]),
            "jobtitle": person.get("role") or "",
            "company": person.get("company") or "",
            "website": next((contact.value for contact in chosen_contacts if contact.kind == "website"), ""),
        },
        "notes": {
            "summary": quick_brief.get("summary", ""),
            "talking_points": quick_brief.get("talking_points", []),
            "source_mode": mode,
        },
    }
    if preview:
        export = create_hubspot_export(
            session,
            lookup,
            payload,
            {"source_mode": "demo", "message": "Demo preview only. No data was sent to HubSpot."},
            "demo",
        )
        return {"export": export, "status": "demo"}
    result = _upsert_hubspot_contact(settings.hubspot_access_token, payload)
    export = create_hubspot_export(session, lookup, payload, result, "completed")
    return {"export": export, "status": "completed"}


def _upsert_hubspot_contact(access_token: str, payload: dict[str, Any]) -> dict[str, Any]:
    email = payload["properties"].get("email")
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    if email:
        search_body = {
            "filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}],
            "properties": ["email", "firstname", "lastname", "jobtitle", "company"],
            "limit": 1,
        }
        with httpx.Client(timeout=15) as client:
            search_response = client.post("https://api.hubapi.com/crm/v3/objects/contacts/search", headers=headers, json=search_body)
            search_response.raise_for_status()
            search_results = search_response.json().get("results", [])
            if search_results:
                contact_id = search_results[0]["id"]
                update_response = client.patch(
                    f"https://api.hubapi.com/crm/v3/objects/contacts/{contact_id}",
                    headers=headers,
                    json={"properties": payload["properties"]},
                )
                update_response.raise_for_status()
                return update_response.json()
            create_response = client.post(
                "https://api.hubapi.com/crm/v3/objects/contacts",
                headers=headers,
                json={"properties": payload["properties"]},
            )
            create_response.raise_for_status()
            return create_response.json()
    with httpx.Client(timeout=15) as client:
        note_response = client.post(
            "https://api.hubapi.com/crm/v3/objects/notes",
            headers=headers,
            json={"properties": {"hs_note_body": payload["notes"]["summary"]}},
        )
        note_response.raise_for_status()
        return note_response.json()
