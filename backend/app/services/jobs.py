from __future__ import annotations

from datetime import datetime, timezone

from sqlmodel import Session

from app.db import engine
from app.models import Lookup
from app.services.lookup_engine import run_deep_enrichment


def run_deep_enrichment_job(lookup_id: str) -> None:
    with Session(engine) as session:
        lookup = session.get(Lookup, lookup_id)
        if not lookup:
            return
        lookup.deep_status = "running"
        lookup.updated_at = datetime.now(timezone.utc)
        session.add(lookup)
        session.commit()
        try:
            run_deep_enrichment(session, lookup)
        except Exception as exc:
            lookup.deep_status = "failed"
            lookup.last_error = str(exc)
            lookup.updated_at = datetime.now(timezone.utc)
            session.add(lookup)
            session.commit()

