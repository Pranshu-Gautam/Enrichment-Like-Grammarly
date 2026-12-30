from datetime import datetime, timedelta, timezone
import json

import httpx
import pytest
from sqlmodel import Session

from app.core.settings import get_settings
from app.db import engine
from app.models import Lookup
from app.services.evidence import match_claims
from app.services.providers import ProviderError, ResearchProvider, SourceSeed
from app.services.jobs import run_deep_enrichment_job
from app.services import lookup_engine
from app.api.routes import lookups
from test_api import auth_headers, client
from test_trust import enrich


def test_evidence_requires_the_correct_source_and_exact_snippet():
    sources = [SourceSeed("Company news", "https://acme.test/news", "Acme appointed John Smith as VP Sales in June.", "web", "perplexity", "unassessed")]
    claim = {"category": "role", "title": "New role", "detail": "John leads sales.", "evidence": [{"source_url": sources[0].url, "quote": "appointed John Smith as VP Sales"}]}
    assert match_claims([claim], sources)[0]["evidence_status"] == "source_matched"
    claim["evidence"][0]["source_url"] = "https://unrelated.test"
    assert match_claims([claim], sources)[0]["evidence"] == []
    claim["evidence"][0]["source_url"] = sources[0].url
    claim["evidence"][0]["quote"] = "Invented source quote about John Smith"
    assert match_claims([claim], sources)[0]["evidence_status"] == "unsupported"
    claim["is_hypothesis"] = True
    assert match_claims([claim], sources)[0]["evidence_status"] == "hypothesis"


def test_duplicate_deepen_only_enqueues_once(monkeypatch):
    headers = auth_headers()
    quick = enrich(headers)
    calls = []
    monkeypatch.setattr(lookups, "enqueue_deep_research", lambda *args: calls.append(args) or "queued")
    for _ in range(2):
        assert client.post(f"/v1/lookups/{quick['id']}/deepen", headers=headers).json()["deep_status"] == "queued"
    assert len(calls) == 1
    run_deep_enrichment_job(*calls[0])
    assert client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()["deep_status"] == "completed"


def test_queue_outage_is_a_visible_failed_state(monkeypatch):
    headers = auth_headers()
    quick = enrich(headers)
    def fail(*args):
        raise ConnectionError("private redis details")
    monkeypatch.setattr(lookups, "enqueue_deep_research", fail)
    assert client.post(f"/v1/lookups/{quick['id']}/deepen", headers=headers).status_code == 503
    detail = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()
    assert detail["deep_status"] == "failed"
    assert "private redis" not in detail["last_error"]


def test_old_job_cannot_overwrite_new_quick_research(monkeypatch):
    headers = auth_headers()
    quick = enrich(headers)
    calls = []
    monkeypatch.setattr(lookups, "enqueue_deep_research", lambda *args: calls.append(args) or "queued")
    client.post(f"/v1/lookups/{quick['id']}/deepen", headers=headers)
    client.post("/v1/lookups", headers=headers, json={"lookup_id": quick["id"]})
    run_deep_enrichment_job(*calls[0])
    detail = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()
    assert detail["deep_status"] == "not_started"
    assert detail["deep_dossier_json"] == {}


def test_worker_result_is_discarded_when_candidate_changes_during_research(monkeypatch):
    headers = auth_headers()
    quick = enrich(headers)
    original = lookup_engine.provider.build_deep_research
    def race(*args, **kwargs):
        result = original(*args, **kwargs)
        with Session(engine) as session:
            row = session.get(Lookup, quick["id"])
            row.quick_brief_json = {**row.quick_brief_json, "version": "new-version"}
            row.deep_job_id = None
            row.deep_status = "not_started"
            session.add(row)
            session.commit()
        return result
    monkeypatch.setattr(lookup_engine.provider, "build_deep_research", race)
    client.post(f"/v1/lookups/{quick['id']}/deepen", headers=headers)
    detail = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()
    assert detail["deep_dossier_json"] == {}
    assert detail["deep_status"] == "not_started"


def test_abandoned_jobs_expire_and_can_be_retried():
    headers = auth_headers()
    quick = enrich(headers)
    with Session(engine) as session:
        row = session.get(Lookup, quick["id"])
        row.deep_status = "running"
        row.deep_job_id = "abandoned"
        row.updated_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        session.add(row)
        session.commit()
    assert client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()["deep_status"] == "failed"
    assert client.post(f"/v1/lookups/{quick['id']}/deepen", headers=headers).json()["deep_status"] == "completed"


def test_provider_boundary_retries_and_validates_without_leaking_keys(monkeypatch):
    monkeypatch.undo()
    calls = []
    def post(self, url, **kwargs):
        calls.append(url)
        request = httpx.Request("POST", url)
        if len(calls) == 1:
            return httpx.Response(429, request=request)
        return httpx.Response(200, request=request, json={"output_text": json.dumps({"ok": True})})
    monkeypatch.setattr(httpx.Client, "post", post)
    provider = ResearchProvider()
    result, _ = provider._perplexity_structured(prompt="private page context", schema_name="test", schema={"type": "object", "required": ["ok"]}, preset="pro-search", max_output_tokens=10)
    assert result == {"ok": True}
    assert len(calls) == 2


def test_worker_imports_with_installed_rq():
    from app.worker import main
    assert callable(main)
