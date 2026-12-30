import os

import pytest
from redis import Redis
from rq import SimpleWorker
from sqlmodel import Session

from app.core.settings import get_settings
from app.db import engine
from app.models import Lookup
from app.services.hosts import allowed_page
from test_api import auth_headers, client
from test_trust import enrich, SELECTION


@pytest.mark.parametrize("url,allowed", [("https://www.linkedin.com/in/a", True), ("https://linkedin.com.attacker.test", False), ("javascript:alert(1)", False), ("https://linkedin.com@attacker.test", False), ("https://example.com", False)])
def test_host_boundary(url, allowed):
    assert allowed_page(url, ["linkedin.com"]) is allowed


def test_api_enforces_host_rules_and_input_bounds():
    headers = auth_headers()
    assert client.post("/v1/lookups/resolve", headers=headers, json={**SELECTION, "page_url": "https://unapproved.test"}).status_code == 403
    assert client.post("/v1/lookups/resolve", headers=headers, json={**SELECTION, "context_snippet": "a" * 321}).status_code == 422
    assert client.put("/v1/settings/workspace", headers=headers, json={"allowed_host_patterns": ["company websites"]}).status_code == 422
    assert client.put("/v1/settings/workspace", headers=headers, json={"allowed_host_patterns": ["example.com"]}).status_code == 200
    assert client.post("/v1/lookups/resolve", headers=headers, json=SELECTION).status_code == 403


def test_workspace_isolation_and_search():
    first, other = auth_headers(), auth_headers()
    record = enrich(first)
    assert client.get(f"/v1/lookups/{record['id']}", headers=other).status_code == 404
    assert client.get("/v1/lookups?q=nobody", headers=first).json() == []
    assert len(client.get("/v1/lookups?q=John&limit=1", headers=first).json()) == 1
    assert client.get("/v1/lookups?offset=-1", headers=first).status_code == 422


@pytest.mark.skipif(not os.getenv("REDIS_TEST_URL"), reason="Set REDIS_TEST_URL to a dedicated test database")
def test_real_redis_rq_roundtrip(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "queue_mode", "rq")
    monkeypatch.setattr(settings, "redis_url", os.environ["REDIS_TEST_URL"])
    headers = auth_headers()
    quick = enrich(headers)
    response = client.post(f"/v1/lookups/{quick['id']}/deepen", headers=headers)
    assert response.json()["deep_status"] == "queued"
    connection = Redis.from_url(settings.redis_url)
    SimpleWorker(["prospect-jobs"], connection=connection).work(burst=True, logging_level="WARNING")
    assert client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()["deep_status"] == "completed"
