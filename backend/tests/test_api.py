import os
from pathlib import Path
import sys

test_db = Path(__file__).resolve().parent / "test.db"
if test_db.exists():
    test_db.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{test_db}"
os.environ["QUEUE_MODE"] = "inline"
os.environ["JWT_SECRET"] = "test-secret"
sys.path.append(str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.db import create_db_and_tables
from app.main import app


create_db_and_tables()
client = TestClient(app)


def auth_headers() -> dict[str, str]:
    register = client.post(
        "/v1/auth/register",
        json={
            "workspace_name": "Acme Revenue",
            "full_name": "Ava Seller",
            "email": "ava@example.com",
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
