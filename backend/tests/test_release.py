import os
from pathlib import Path
from datetime import datetime, timedelta, timezone

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import inspect
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.security import create_access_token, hash_password, verify_password
from app.core.settings import Settings, get_settings
from app.db import engine
from app.models import Lookup, ContactMethod, User, Workspace, WorkspaceIntegration, CRMExport
from app.services import hubspot
from test_api import auth_headers, client
from test_trust import enrich, stub_live


def connection(headers):
    response = client.put("/v1/settings/hubspot", headers=headers, json={"access_token": "private-test-token"})
    assert response.status_code == 204, response.text


def test_connections_are_workspace_scoped_encrypted_and_never_returned():
    headers, other = auth_headers(), auth_headers()
    connection(headers)
    assert client.get("/v1/settings/integrations", headers=headers).json()["hubspot"] is True
    assert client.get("/v1/settings/integrations", headers=other).json()["hubspot"] is False
    assert "private-test-token" not in client.get("/v1/settings/workspace", headers=headers).text
    with Session(engine) as session:
        records = session.exec(select(WorkspaceIntegration)).all()
        assert all(record.token_ciphertext != "private-test-token" for record in records)
    assert client.delete("/v1/settings/hubspot", headers=headers).status_code == 204
    assert client.get("/v1/settings/integrations", headers=headers).json()["hubspot"] is False


def test_workspace_members_cannot_replace_owner_connections():
    headers = auth_headers()
    quick = enrich(headers)
    with Session(engine) as session:
        workspace_id = session.get(Lookup, quick["id"]).workspace_id
        member = User(workspace_id=workspace_id, email=f"member-{quick['id']}@example.com", full_name="Member", hashed_password=hash_password("test-password"))
        session.add(member); session.commit(); session.refresh(member)
        member_headers = {"Authorization": f"Bearer {create_access_token(member.id, workspace_id)}"}
    assert client.put("/v1/settings/hubspot", headers=member_headers, json={"access_token": "member-test-token"}).status_code == 403
    assert client.put("/v1/settings/workspace", headers=member_headers, json={}).status_code == 403


def test_preview_policy_and_retry_safe_note_association(monkeypatch):
    stub_live(monkeypatch)
    headers = auth_headers()
    quick = enrich(headers)
    connection(headers)
    calls = []
    monkeypatch.setattr(hubspot, "_create_hubspot_note", lambda *args: calls.append(args) or {"id": "note-1"})
    response = client.get(f"/v1/lookups/{quick['id']}/hubspot-preview", headers=headers)
    assert response.json()["requires_contact_id"] is True
    assert client.post(f"/v1/lookups/{quick['id']}/hubspot-sync", headers=headers, json={"include_inferred": True}).status_code == 403
    for _ in range(2):
        response = client.post(f"/v1/lookups/{quick['id']}/hubspot-sync", headers=headers, json={"contact_id": "123"})
        assert response.json()["lookup_status"] == "completed"
    assert len(calls) == 1
    assert calls[0][1] == "123"


def test_partial_note_failure_is_recorded_and_not_replayed(monkeypatch):
    stub_live(monkeypatch)
    headers = auth_headers(); quick = enrich(headers); connection(headers)
    calls = []
    def fail(*args):
        calls.append(args)
        raise httpx.ReadTimeout("sensitive response content")
    monkeypatch.setattr(hubspot, "_create_hubspot_note", fail)
    for _ in range(2):
        response = client.post(f"/v1/lookups/{quick['id']}/hubspot-sync", headers=headers, json={"contact_id": "321"})
        assert response.json()["lookup_status"] == "partial"
        assert "sensitive response content" not in response.text
    assert len(calls) == 1


def test_new_research_resets_current_crm_status_and_interrupted_exports_expire(monkeypatch):
    headers = auth_headers(); quick = enrich(headers)
    client.post(f"/v1/lookups/{quick['id']}/hubspot-sync", headers=headers, json={})
    client.post("/v1/lookups", headers=headers, json={"lookup_id": quick["id"]})
    assert client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()["hubspot_status"] == "not_started"
    with Session(engine) as session:
        lookup = session.get(Lookup, quick["id"])
        lookup.hubspot_status = "running"
        session.add(lookup)
        session.add(CRMExport(lookup_id=lookup.id, status="running", payload_json={"research_version": lookup.quick_brief_json["version"]}, updated_at=datetime.now(timezone.utc) - timedelta(minutes=5)))
        session.commit()
    detail = client.get(f"/v1/lookups/{quick['id']}", headers=headers).json()
    assert detail["hubspot_status"] == "needs_review"


def test_delete_research_is_isolated_and_removes_children():
    headers, other = auth_headers(), auth_headers()
    quick = enrich(headers)
    assert client.delete(f"/v1/lookups/{quick['id']}", headers=other).status_code == 404
    assert client.delete(f"/v1/lookups/{quick['id']}", headers=headers).status_code == 204
    assert client.get(f"/v1/lookups/{quick['id']}", headers=headers).status_code == 404
    with Session(engine) as session:
        assert session.exec(select(ContactMethod).where(ContactMethod.lookup_id == quick["id"])).all() == []


def test_lookup_allowance_is_enforced(monkeypatch):
    headers = auth_headers(); enrich(headers)
    monkeypatch.setattr(get_settings(), "max_lookups_per_day", 1)
    from test_trust import SELECTION
    assert client.post("/v1/lookups/resolve", headers=headers, json=SELECTION).status_code == 429


def test_production_rejects_placeholder_configuration():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", JWT_SECRET="change-me")
    from bcrypt import hashpw, gensalt
    legacy = hashpw(b"legacy-password", gensalt()).decode()
    assert verify_password("legacy-password", legacy)
    assert verify_password("new-password", hash_password("new-password"))
    assert not verify_password("wrong-password", legacy)


def test_context_role_stops_before_employer_and_preserves_name_case():
    from app.services.providers import guess_role, normalize_name
    assert guess_role("", "Maya is the VP Revenue Operations at Northwind.") == "VP Revenue Operations"
    assert normalize_name("  Jane McDonald  ") == "Jane McDonald"


def migrate(connection):
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")
    assert MigrationContext.configure(connection).get_current_revision() == "b8c10dcfce9f"


def test_migration_creates_and_adopts_without_losing_records(tmp_path):
    for legacy in (False, True):
        database = create_engine(f"sqlite:///{tmp_path / ('legacy.db' if legacy else 'new.db')}")
        if legacy:
            SQLModel.metadata.create_all(database)
            with Session(database) as session:
                session.add(Workspace(id="existing", name="Existing", slug="existing")); session.commit()
        with database.begin() as conn:
            migrate(conn)
            migrate(conn)
            assert "workspaceintegration" in inspect(conn).get_table_names()
        if legacy:
            with Session(database) as session: assert session.get(Workspace, "existing").name == "Existing"


@pytest.mark.skipif(not os.getenv("POSTGRES_TEST_URL"), reason="Set a dedicated POSTGRES_TEST_URL")
def test_postgres_migration():
    database = create_engine(os.environ["POSTGRES_TEST_URL"])
    with database.begin() as conn: migrate(conn)
