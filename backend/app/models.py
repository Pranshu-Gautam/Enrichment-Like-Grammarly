from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, Column, DateTime, String, Text
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Workspace(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    name: str
    slug: str = Field(sa_column=Column(String, unique=True, index=True))
    settings_json: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, default=dict))
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))


class User(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    workspace_id: str = Field(foreign_key="workspace.id", index=True)
    email: str = Field(sa_column=Column(String, unique=True, index=True, nullable=False))
    full_name: str
    hashed_password: str
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))


class Lookup(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    workspace_id: str = Field(foreign_key="workspace.id", index=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    selected_text: str
    page_url: str
    page_title: str
    context_snippet: str = ""
    resolved_status: str = Field(default="pending", index=True)
    quick_status: str = Field(default="not_started", index=True)
    deep_status: str = Field(default="not_started", index=True)
    hubspot_status: str = Field(default="not_started", index=True)
    selected_candidate_id: str | None = Field(default=None, foreign_key="candidate.id", index=True)
    quick_brief_json: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, default=dict))
    deep_dossier_json: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, default=dict))
    deep_job_id: str | None = None
    last_error: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))


class Candidate(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    lookup_id: str = Field(foreign_key="lookup.id", index=True)
    full_name: str
    role: str | None = None
    company: str | None = None
    linkedin_url: str | None = None
    summary: str = ""
    confidence: float = 0.0
    is_selected: bool = False
    provider: str = "synthetic"
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))


class SourceDocument(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    lookup_id: str = Field(foreign_key="lookup.id", index=True)
    title: str
    url: str
    snippet: str
    source_type: str = "web"
    provider: str = "synthetic"
    credibility: str = "unassessed"
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))


class ContactMethod(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    lookup_id: str = Field(foreign_key="lookup.id", index=True)
    kind: str
    value: str
    confidence_tier: str
    provider: str
    source_url: str | None = None
    notes: str = ""
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))


class ResearchFinding(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    lookup_id: str = Field(foreign_key="lookup.id", index=True)
    category: str
    title: str
    detail: str
    citations_json: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False, default=list))
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))


class CRMExport(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    lookup_id: str = Field(foreign_key="lookup.id", index=True)
    target: str = "hubspot"
    status: str = "pending"
    external_object_id: str | None = None
    payload_json: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, default=dict))
    result_json: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, default=dict))
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))


class WorkspaceIntegration(SQLModel, table=True):
    workspace_id: str = Field(foreign_key="workspace.id", primary_key=True)
    token_ciphertext: str
    updated_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))
