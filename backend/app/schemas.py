from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator, field_validator, SecretStr
from app.services.hosts import normalize_host_rule

from app.services.trust import SourceMode, contact_tier, source_mode
from app.services.evidence import Evidence


class WorkspaceRead(BaseModel):
    id: str
    name: str
    slug: str
    settings_json: dict[str, Any]

    model_config = ConfigDict(from_attributes=True)


class UserRead(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    workspace_id: str

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead
    workspace: WorkspaceRead


class RegisterRequest(BaseModel):
    workspace_name: str = Field(min_length=2, max_length=120)
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=1024)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=1024)


class ResolveRequest(BaseModel):
    selected_text: str = Field(min_length=2, max_length=160)
    page_url: str = Field(max_length=2048)
    page_title: str = Field(default="", max_length=500)
    context_snippet: str = Field(default="", max_length=320)


class CandidateRead(BaseModel):
    id: str
    full_name: str
    role: str | None
    company: str | None
    linkedin_url: str | None
    summary: str
    confidence: float
    is_selected: bool
    provider: str

    model_config = ConfigDict(from_attributes=True)


class ResolveResponse(BaseModel):
    lookup_id: str
    source_mode: SourceMode
    auto_selected: bool
    selected_candidate: CandidateRead | None = None
    candidates: list[CandidateRead]


class StartLookupRequest(BaseModel):
    lookup_id: str
    candidate_id: str | None = None


class ContactMethodRead(BaseModel):
    id: str
    kind: str
    value: str
    confidence_tier: str
    provider: str
    source_url: str | None
    notes: str

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="after")
    def conservative_tier(self) -> "ContactMethodRead":
        self.confidence_tier = contact_tier(self.confidence_tier, self.provider)
        return self


class SourceDocumentRead(BaseModel):
    id: str
    title: str
    url: str
    snippet: str
    source_type: str
    provider: str
    credibility: str
    publisher: str | None = None
    published_at: str | None = None
    retrieved_at: str | None = None

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="after")
    def conservative_credibility(self) -> "SourceDocumentRead":
        self.credibility = "demo" if source_mode(self.provider) == "demo" else "unassessed"
        return self


class ResearchFindingRead(BaseModel):
    id: str
    category: str
    title: str
    detail: str
    citations_json: list[str]
    evidence: list[Evidence] = Field(default_factory=list)
    evidence_status: str = "unsupported"
    is_hypothesis: bool = False

    model_config = ConfigDict(from_attributes=True)


class CRMExportRead(BaseModel):
    id: str
    target: str
    status: str
    external_object_id: str | None
    payload_json: dict[str, Any]
    result_json: dict[str, Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="after")
    def legacy_demo_export(self) -> "CRMExportRead":
        mode = source_mode((self.payload_json.get("notes") or {}).get("source_mode"))
        if mode == "demo" or str(self.result_json.get("id", "")).startswith("demo-"):
            self.status = "demo"
            self.external_object_id = None
        return self


class LookupListItem(BaseModel):
    id: str
    source_mode: SourceMode = "unknown"
    selected_text: str
    page_title: str
    resolved_status: str
    quick_status: str
    deep_status: str
    hubspot_status: str
    created_at: datetime
    updated_at: datetime
    quick_brief_json: dict[str, Any]

    model_config = ConfigDict(from_attributes=True)


class LookupDetail(BaseModel):
    id: str
    source_mode: SourceMode
    selected_text: str
    page_url: str
    page_title: str
    context_snippet: str
    resolved_status: str
    quick_status: str
    deep_status: str
    hubspot_status: str
    quick_brief_json: dict[str, Any]
    deep_dossier_json: dict[str, Any]
    last_error: str | None
    created_at: datetime
    updated_at: datetime
    candidates: list[CandidateRead]
    contacts: list[ContactMethodRead]
    sources: list[SourceDocumentRead]
    findings: list[ResearchFindingRead]
    crm_exports: list[CRMExportRead]


class DeepenResponse(BaseModel):
    lookup_id: str
    deep_status: str
    job_mode: str


class HubSpotSyncRequest(BaseModel):
    include_inferred: bool = False
    contact_id: str | None = Field(default=None, pattern=r"^[0-9]{1,30}$")


class HubSpotConnectionUpdate(BaseModel):
    access_token: SecretStr = Field(min_length=8, max_length=4000)


class HubSpotSyncResponse(BaseModel):
    export: CRMExportRead
    lookup_status: str


class WorkspaceSettingsRead(BaseModel):
    hubspot_default_owner: str = ""
    sync_inferred_contacts: bool = False
    allowed_host_patterns: list[str] = ["linkedin.com"]


class WorkspaceSettingsUpdate(BaseModel):
    hubspot_default_owner: str = ""
    sync_inferred_contacts: bool = False
    allowed_host_patterns: list[str] = Field(default_factory=lambda: ["linkedin.com"], max_length=50)

    @field_validator("allowed_host_patterns")
    @classmethod
    def valid_hosts(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(normalize_host_rule(value) for value in values))


class IntegrationStatusRead(BaseModel):
    perplexity: bool
    hubspot: bool
    queue_mode: str
    research_mode: SourceMode
    research_ready: bool
    hubspot_mode: str
