import httpx
import pytest
from pydantic import ValidationError
from sqlmodel import Session, select

from app.core.settings import Settings, get_settings
from app.db import engine
from app.models import Candidate, ContactMethod, CRMExport, Lookup, SourceDocument
from app.services import hubspot
from app.services.providers import ResearchProvider, normalize_confidence_tier
from app.services.trust import ResearchModeError
from test_api import auth_headers, client


SELECTION = {
    "selected_text": "John Smith",
    "page_url": "https://www.linkedin.com/in/john-smith",
    "page_title": "John Smith at Acme | LinkedIn",
    "context_snippet": "John Smith is the VP Sales at Acme.",
}


def stub_live(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "research_mode", "live")
    monkeypatch.setattr(settings, "perplexity_api_key", "test-provider-key")

    def response(self, *, schema_name, **kwargs):
        if schema_name == "resolve_candidates":
            return {"candidates": [{"full_name": "John Smith", "role": "VP Sales", "company": "Acme", "linkedin_url": "", "summary": "Provider candidate", "confidence": 0.9}]}, []
        if schema_name == "quick_prospect_brief":
            return {"summary": "Provider brief", "role": "VP Sales", "company": "Acme", "linkedin_url": "", "contacts": [
                {"kind": "email", "value": "unknown@acme.test"},
                {"kind": "phone", "value": "+15555550101", "confidence_tier": "verified"},
                {"kind": "website", "value": "https://acme.test", "confidence_tier": "provider-sourced"},
            ]}, [{"url": "https://news.test/story", "title": "News report"}]
        return {"headline": "Provider dossier"}, []

    monkeypatch.setattr(ResearchProvider, "_perplexity_structured", response)


def enrich(headers):
    resolved = client.post("/v1/lookups/resolve", headers=headers, json=SELECTION)
    assert resolved.status_code == 200, resolved.text
    body = resolved.json()
    quick = client.post("/v1/lookups", headers=headers, json={"lookup_id": body["lookup_id"], "candidate_id": body["selected_candidate"]["id"]})
    assert quick.status_code == 200, quick.text
    return quick.json()


def test_default_is_live_and_mode_is_validated(monkeypatch):
    monkeypatch.delenv("RESEARCH_MODE")
    assert Settings(_env_file=None).research_mode == "live"
    with pytest.raises(ValidationError):
        Settings(_env_file=None, RESEARCH_MODE="automatic")


@pytest.mark.parametrize("value", ["", "unknown", "typo", "UNVERIFIED"])
def test_missing_or_unrecognized_confidence_is_unverified(value):
    assert normalize_confidence_tier(value) == "unverified"


def test_live_without_key_returns_503_not_demo(monkeypatch):
    monkeypatch.setattr(get_settings(), "research_mode", "live")
    headers = auth_headers()
    response = client.post("/v1/lookups/resolve", headers=headers, json=SELECTION)
    assert response.status_code == 503
    assert "PERPLEXITY_API_KEY" in response.json()["detail"]
    saved = client.get("/v1/lookups", headers=headers).json()[0]
    assert saved["source_mode"] == "live"
    assert saved["resolved_status"] == "failed"
    detail = client.get(f"/v1/lookups/{saved['id']}", headers=headers).json()
    assert detail["candidates"] == []
    status = client.get("/v1/settings/integrations").json()
    assert status["research_ready"] is False
    assert status["hubspot_mode"] == "unavailable"


@pytest.mark.parametrize("operation", ["quick", "deep", "sources", "contacts"])
def test_all_provider_paths_require_live_credentials(monkeypatch, operation):
    monkeypatch.setattr(get_settings(), "research_mode", "live")
    provider = ResearchProvider()
    with pytest.raises(ResearchModeError, match="PERPLEXITY_API_KEY"):
        if operation == "quick":
            provider.build_quick_research("John Smith", "", "", "", "", "", "")
        elif operation == "deep":
            provider.build_deep_research("John Smith", "", "", "", "", "", "", "", [])
        elif operation == "sources":
            provider.search_sources("John Smith", "", "")
        else:
            provider.enrich_contacts("John Smith", "", "")


def test_live_empty_results_return_no_matches_not_synthetic(monkeypatch):
    stub_live(monkeypatch)
    monkeypatch.setattr(ResearchProvider, "_perplexity_structured", lambda *a, **k: ({"candidates": []}, []))
    headers = auth_headers()
    response = client.post("/v1/lookups/resolve", headers=headers, json=SELECTION)
    assert response.status_code == 200
    assert response.json()["source_mode"] == "live"
    assert response.json()["candidates"] == []
    assert response.json()["auto_selected"] is False
    saved = client.get("/v1/lookups", headers=headers).json()[0]
    assert saved["resolved_status"] == "no_matches"


def test_live_provider_failure_never_falls_back_to_demo(monkeypatch):
    stub_live(monkeypatch)

    def fail(*args, **kwargs):
        raise httpx.ReadTimeout("provider timed out")

    monkeypatch.setattr(ResearchProvider, "_perplexity_structured", fail)
    response = client.post("/v1/lookups/resolve", headers=auth_headers(), json=SELECTION)
    assert response.status_code == 502


def test_live_trust_labels_and_dossier(monkeypatch):
    stub_live(monkeypatch)
    headers = auth_headers()
    quick = enrich(headers)
    assert quick["source_mode"] == quick["quick_brief_json"]["source_mode"] == "live"
    assert quick["quick_brief_json"]["person"]["linkedin_url"] in (None, "")
    assert {c["confidence_tier"] for c in quick["contacts"]} == {"unverified", "provider-sourced"}
    assert all(c["source_url"] is None for c in quick["contacts"])
    assert quick["quick_brief_json"]["contact_summary"]["verified"] == 0
    assert quick["quick_brief_json"]["contact_summary"]["unverified"] == 2
    assert quick["sources"][0]["credibility"] == "unassessed"
    assert client.post(f"/v1/lookups/{quick['id']}/deepen", headers=headers).json()["deep_status"] == "completed"
    dossier = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()["deep_dossier_json"]
    assert dossier["source_mode"] == "live"


def test_no_profile_or_email_invented_from_news_domain(monkeypatch):
    stub_live(monkeypatch)
    provider = ResearchProvider()
    contacts = provider._normalize_contacts([], sources=provider._source_seeds_from_results([{"url": "https://news.test/story"}], ""), full_name="John Smith", linkedin_url="", fallback_page_url="https://news.test/story")
    assert contacts == []


def test_provider_profile_is_not_verified(monkeypatch):
    stub_live(monkeypatch)
    contacts = ResearchProvider()._normalize_contacts([], sources=[], full_name="John Smith", linkedin_url=SELECTION["page_url"], fallback_page_url="")
    assert len(contacts) == 1
    assert contacts[0].confidence_tier == "provider-sourced"


@pytest.mark.parametrize("configured", [False, True])
def test_demo_never_calls_providers_or_live_crm(monkeypatch, configured):
    if configured:
        monkeypatch.setattr(get_settings(), "perplexity_api_key", "present-but-unused")
        monkeypatch.setattr(get_settings(), "hubspot_access_token", "present-but-unused")
    headers = auth_headers()
    quick = enrich(headers)
    assert all(c["confidence_tier"] == "demo" for c in quick["contacts"])
    assert all(s["credibility"] == "demo" for s in quick["sources"])
    client.post(f"/v1/lookups/{quick['id']}/deepen", headers=headers)
    detail = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()
    assert detail["deep_dossier_json"]["source_mode"] == "demo"
    response = client.post(f"/v1/lookups/{quick['id']}/hubspot-sync", headers=headers, json={})
    assert response.json()["lookup_status"] == "demo"
    assert "No data was sent" in response.json()["export"]["result_json"]["message"]
    assert response.json()["export"]["external_object_id"] is None
    assert client.get("/v1/lookups", headers=headers).json()[0]["hubspot_status"] == "demo"


def test_demo_record_stays_preview_after_switching_to_live(monkeypatch):
    headers = auth_headers()
    quick = enrich(headers)
    assert client.put("/v1/settings/workspace", headers=headers, json={"sync_inferred_contacts": True}).status_code == 200
    stub_live(monkeypatch)
    monkeypatch.setattr(get_settings(), "hubspot_access_token", "present-but-unused")
    response = client.post(f"/v1/lookups/{quick['id']}/hubspot-sync", headers=headers, json={"include_inferred": True})
    assert response.json()["lookup_status"] == "demo"
    assert client.post(f"/v1/lookups/{quick['id']}/deepen", headers=headers).status_code == 409
    assert client.post("/v1/lookups", headers=headers, json={"lookup_id": quick["id"]}).status_code == 409


def test_live_missing_crm_token_returns_503_without_export(monkeypatch):
    stub_live(monkeypatch)
    headers = auth_headers()
    quick = enrich(headers)
    response = client.post(f"/v1/lookups/{quick['id']}/hubspot-sync", headers=headers, json={})
    assert response.status_code == 503
    detail = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()
    assert detail["crm_exports"] == []
    assert detail["hubspot_status"] == "not_started"


def test_live_crm_uses_returned_result_and_excludes_unverified(monkeypatch):
    stub_live(monkeypatch)
    monkeypatch.setattr(get_settings(), "hubspot_access_token", "test-crm-key")
    calls = []

    def upsert(token, payload):
        calls.append(payload)
        return {"id": "contact-123"}

    monkeypatch.setattr(hubspot, "_upsert_hubspot_contact", upsert)
    headers = auth_headers()
    quick = enrich(headers)
    assert client.put("/v1/settings/hubspot", headers=headers, json={"access_token": "test-crm-key"}).status_code == 204
    monkeypatch.setattr(hubspot, "_create_hubspot_note", lambda *args: {"id": "note-123"})
    with Session(engine) as session:
        contact = session.exec(select(ContactMethod).where(ContactMethod.lookup_id == quick["id"], ContactMethod.kind == "email")).first()
        contact.confidence_tier = "provider-sourced"
        session.add(contact)
        session.commit()
    response = client.post(f"/v1/lookups/{quick['id']}/hubspot-sync", headers=headers, json={})
    assert response.status_code == 200
    assert response.json()["lookup_status"] == "completed"
    assert response.json()["export"]["external_object_id"] == "contact-123"
    assert calls[0]["properties"]["email"] == "unknown@acme.test"
    assert calls[0]["properties"]["website"] == "https://acme.test"


def test_legacy_synthetic_labels_and_completed_demo_export_are_corrected(monkeypatch):
    headers = auth_headers()
    quick = enrich(headers)
    with Session(engine) as session:
        lookup = session.get(Lookup, quick["id"])
        lookup.quick_brief_json = {**lookup.quick_brief_json, "source_mode": "synthetic", "contact_summary": {"verified": 99}}
        lookup.hubspot_status = "completed"
        for contact in session.exec(select(ContactMethod).where(ContactMethod.lookup_id == lookup.id)).all():
            contact.confidence_tier = "verified"
            session.add(contact)
        session.add(CRMExport(lookup_id=lookup.id, status="completed", external_object_id="demo-old", payload_json={"notes": {"source_mode": "synthetic"}}, result_json={"id": "demo-old"}))
        session.add(lookup)
        session.commit()
    stub_live(monkeypatch)
    detail = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()
    assert detail["source_mode"] == "demo"
    assert all(c["confidence_tier"] == "demo" for c in detail["contacts"])
    assert detail["quick_brief_json"]["contact_summary"]["verified"] == 0
    assert detail["hubspot_status"] == detail["crm_exports"][0]["status"] == "demo"
    assert detail["crm_exports"][0]["external_object_id"] is None
    history = client.get("/v1/lookups", headers=headers).json()[0]
    assert history["quick_brief_json"]["contact_summary"]["verified"] == 0


def test_unknown_saved_mode_cannot_sync(monkeypatch):
    headers = auth_headers()
    quick = enrich(headers)
    with Session(engine) as session:
        lookup = session.get(Lookup, quick["id"])
        lookup.quick_brief_json = {"summary": "Old record"}
        for model in (Candidate, ContactMethod, SourceDocument):
            for record in session.exec(select(model).where(model.lookup_id == lookup.id)).all():
                record.provider = "unknown"
                if model is ContactMethod:
                    record.confidence_tier = "unverified"
                session.add(record)
        session.add(lookup)
        session.commit()
    assert client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()["source_mode"] == "unknown"
    assert client.post(f"/v1/lookups/{quick['id']}/hubspot-sync", headers=headers, json={}).status_code == 409


def test_demo_marker_wins_over_live_label(monkeypatch):
    headers = auth_headers()
    quick = enrich(headers)
    with Session(engine) as session:
        lookup = session.get(Lookup, quick["id"])
        lookup.quick_brief_json = {**lookup.quick_brief_json, "source_mode": "live"}
        session.add(lookup)
        session.commit()
    stub_live(monkeypatch)
    monkeypatch.setattr(get_settings(), "hubspot_access_token", "unused")
    response = client.post(f"/v1/lookups/{quick['id']}/hubspot-sync", headers=headers, json={})
    assert response.json()["lookup_status"] == "demo"


def test_legacy_live_verified_guesses_are_unverified_on_read_and_export(monkeypatch):
    stub_live(monkeypatch)
    headers = auth_headers()
    quick = enrich(headers)
    with Session(engine) as session:
        contact = session.exec(select(ContactMethod).where(ContactMethod.lookup_id == quick["id"])).first()
        contact.confidence_tier = "verified"
        session.add(contact)
        session.commit()
    detail = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()
    assert all(c["confidence_tier"] != "verified" for c in detail["contacts"])
    assert detail["quick_brief_json"]["contact_summary"]["verified"] == 0


def test_pattern_contacts_in_legacy_demo_records_stay_demo(monkeypatch):
    headers = auth_headers()
    quick = enrich(headers)
    with Session(engine) as session:
        session.add(ContactMethod(lookup_id=quick["id"], kind="email", value="guess@news.test", confidence_tier="inferred", provider="pattern"))
        session.commit()
    detail = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()
    assert all(c["confidence_tier"] == "demo" for c in detail["contacts"])


def test_quick_provider_failure_preserves_previous_contacts(monkeypatch):
    stub_live(monkeypatch)
    headers = auth_headers()
    quick = enrich(headers)

    def fail(*args, **kwargs):
        raise httpx.ReadTimeout("provider timed out")

    monkeypatch.setattr(ResearchProvider, "_perplexity_structured", fail)
    response = client.post("/v1/lookups", headers=headers, json={"lookup_id": quick["id"]})
    assert response.status_code == 502
    detail = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()
    assert detail["quick_status"] == "failed"
    assert {c["id"] for c in detail["contacts"]} == {c["id"] for c in quick["contacts"]}
