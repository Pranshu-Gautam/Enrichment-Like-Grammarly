"""Conservative trust interpretation, including records saved before explicit modes."""
from typing import Literal

from sqlmodel import Session, select

from app.models import Candidate, ContactMethod, Lookup, SourceDocument

SourceMode = Literal["demo", "live", "unknown"]


class ResearchModeError(ValueError):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.status_code = status_code


def source_mode(value: object) -> SourceMode:
    if value in ("demo", "synthetic"):
        return "demo"
    if value in ("live", "perplexity"):
        return "live"
    return "unknown"


def lookup_source_mode(session: Session, lookup: Lookup) -> SourceMode:
    declared = source_mode((lookup.quick_brief_json or {}).get("source_mode"))
    candidates = session.exec(select(Candidate).where(Candidate.lookup_id == lookup.id)).all()
    # Any synthetic material makes the entire record unsuitable for live export.
    for model in (Candidate, ContactMethod, SourceDocument):
        rows = candidates if model is Candidate else session.exec(select(model).where(model.lookup_id == lookup.id)).all()
        if any(source_mode(row.provider) == "demo" or getattr(row, "confidence_tier", None) == "demo" for row in rows):
            return "demo"
    if declared != "unknown":
        return declared
    if candidates and all(candidate.provider == "perplexity" for candidate in candidates):
        return "live"
    return "unknown"


def contact_tier(tier: str, provider: str, mode: SourceMode = "unknown") -> str:
    if mode == "demo" or tier == "demo" or provider in {"synthetic", "demo"}:
        return "demo"
    if provider == "pattern":
        return "inferred"
    if tier == "verified":
        # This version has no independent verification service. Model assertions
        # and historical labels cannot establish verification.
        return "unverified"
    return tier if tier in {"provider-sourced", "inferred", "unverified"} else "unverified"


def require_matching_mode(session: Session, lookup: Lookup, mode: str) -> None:
    if lookup_source_mode(session, lookup) != mode:
        raise ResearchModeError("This lookup belongs to a different or unknown research mode. Start a new lookup.")
