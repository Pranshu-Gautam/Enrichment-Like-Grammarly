from datetime import datetime, timezone

from sqlalchemy import update
from sqlmodel import Session

from app.db import engine
from app.models import Lookup
from app.services.lookup_engine import run_deep_enrichment
from app.services.providers import ProviderError
from app.services.trust import ResearchModeError


def public_error(exc: Exception) -> str:
    if isinstance(exc, (ResearchModeError, ProviderError)):
        return str(exc)
    return "Research failed. Please retry."


def run_deep_enrichment_job(lookup_id: str, job_id: str, version: str | None) -> None:
    with Session(engine) as session:
        changed = session.execute(update(Lookup).where(
            Lookup.id == lookup_id, Lookup.deep_job_id == job_id, Lookup.deep_status == "queued",
        ).values(deep_status="running", updated_at=datetime.now(timezone.utc)))
        session.commit()
        if not changed.rowcount:
            return
        lookup = session.get(Lookup, lookup_id)
        try:
            run_deep_enrichment(session, lookup, job_id, version)
        except Exception as exc:
            session.rollback()
            session.execute(update(Lookup).where(Lookup.id == lookup_id, Lookup.deep_job_id == job_id).values(
                deep_status="failed", last_error=public_error(exc), updated_at=datetime.now(timezone.utc),
            ))
            session.commit()
