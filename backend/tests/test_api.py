import os
from pathlib import Path
import sys
from uuid import uuid4

test_db = Path(__file__).resolve().parent / "test.db"
if test_db.exists():
    test_db.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{test_db}"
os.environ["QUEUE_MODE"] = "inline"
os.environ["JWT_SECRET"] = "test-secret"
sys.path.append(str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.api.routes import lookups as lookups_route
from app.db import create_db_and_tables
from app.main import app
from app.services import lookup_engine as lookup_engine_service


create_db_and_tables()
client = TestClient(app)


def auth_headers(email: str | None = None) -> dict[str, str]:
    user_email = email or f"ava-{uuid4().hex[:8]}@example.com"
    register = client.post(
        "/v1/auth/register",
        json={
            "workspace_name": "Acme Revenue",
            "full_name": "Ava Seller",
            "email": user_email,
            "password": "strongpass123",
        },
    )
    token = register.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_lookup_flow() -> None:
    headers = auth_headers()
    resolve = client.post(
        "/v1/lookups/resolve",
        headers=headers,
        json={
            "selected_text": "John Smith",
            "page_url": "https://www.linkedin.com/in/john-smith",
            "page_title": "John Smith at Acme | LinkedIn",
            "context_snippet": "John Smith is the VP Sales at Acme and leads the revenue team.",
        },
    )
    assert resolve.status_code == 200
    lookup_id = resolve.json()["lookup_id"]
    selected_candidate = resolve.json()["selected_candidate"]

    quick = client.post(
        "/v1/lookups",
        headers=headers,
        json={"lookup_id": lookup_id, "candidate_id": selected_candidate["id"]},
    )
    assert quick.status_code == 200
    assert quick.json()["quick_status"] == "completed"
    assert quick.json()["contacts"]

    deepen = client.post(f"/v1/lookups/{lookup_id}/deepen", headers=headers)
    assert deepen.status_code == 200
    assert deepen.json()["deep_status"] == "completed"

    sync = client.post(f"/v1/lookups/{lookup_id}/hubspot-sync", headers=headers, json={"include_inferred": False})
    assert sync.status_code == 200
    assert sync.json()["lookup_status"] == "completed"


def test_cors_preflight_allows_loopback_web_origin() -> None:
    response = client.options(
        "/v1/auth/register",
        headers={
            "Origin": "http://127.0.0.1:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200


def test_integration_status_shape() -> None:
    response = client.get("/v1/settings/integrations")
    assert response.status_code == 200
    assert response.json().keys() == {"perplexity", "hubspot", "queue_mode"}


def test_resolve_failure_marks_lookup_failed(monkeypatch) -> None:
    def fail_resolve(*args, **kwargs):
        raise RuntimeError("resolve failed")

    monkeypatch.setattr(lookups_route, "resolve_lookup", fail_resolve)
    headers = auth_headers()
    response = client.post(
        "/v1/lookups/resolve",
        headers=headers,
        json={
            "selected_text": "John Smith",
            "page_url": "https://www.linkedin.com/in/john-smith",
            "page_title": "John Smith at Acme | LinkedIn",
            "context_snippet": "John Smith is the VP Sales at Acme and leads the revenue team.",
        },
    )
    assert response.status_code == 502
    lookups = client.get("/v1/lookups", headers=headers)
    assert lookups.status_code == 200
    assert lookups.json()[0]["resolved_status"] == "failed"


def test_quick_failure_marks_lookup_failed(monkeypatch) -> None:
    headers = auth_headers()
    resolve = client.post(
        "/v1/lookups/resolve",
        headers=headers,
        json={
            "selected_text": "John Smith",
            "page_url": "https://www.linkedin.com/in/john-smith",
            "page_title": "John Smith at Acme | LinkedIn",
            "context_snippet": "John Smith is the VP Sales at Acme and leads the revenue team.",
        },
    )
    lookup_id = resolve.json()["lookup_id"]
    selected_candidate = resolve.json()["selected_candidate"]

    def fail_quick(*args, **kwargs):
        raise RuntimeError("quick brief failed")

    monkeypatch.setattr(lookups_route, "run_quick_enrichment", fail_quick)
    quick = client.post(
        "/v1/lookups",
        headers=headers,
        json={"lookup_id": lookup_id, "candidate_id": selected_candidate["id"]},
    )
    assert quick.status_code == 502

    detail = client.get(f"/v1/lookups/{lookup_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["quick_status"] == "failed"
    assert detail.json()["last_error"] == "quick brief failed"


def test_inline_deepen_failure_returns_failed_status(monkeypatch) -> None:
    headers = auth_headers()
    resolve = client.post(
        "/v1/lookups/resolve",
        headers=headers,
        json={
            "selected_text": "John Smith",
            "page_url": "https://www.linkedin.com/in/john-smith",
            "page_title": "John Smith at Acme | LinkedIn",
            "context_snippet": "John Smith is the VP Sales at Acme and leads the revenue team.",
        },
    )
    lookup_id = resolve.json()["lookup_id"]
    selected_candidate = resolve.json()["selected_candidate"]
    quick = client.post(
        "/v1/lookups",
        headers=headers,
        json={"lookup_id": lookup_id, "candidate_id": selected_candidate["id"]},
    )
    assert quick.status_code == 200

    def fail_deep(*args, **kwargs):
        raise RuntimeError("deep failed")

    monkeypatch.setattr(lookup_engine_service.provider, "build_deep_research", fail_deep)
    deepen = client.post(f"/v1/lookups/{lookup_id}/deepen", headers=headers)
    assert deepen.status_code == 200
    assert deepen.json()["deep_status"] == "failed"

    detail = client.get(f"/v1/lookups/{lookup_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["deep_status"] == "failed"
    assert detail.json()["last_error"] == "deep failed"
