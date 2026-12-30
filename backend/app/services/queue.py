from redis import Redis
from rq import Queue
from sqlmodel import Session

from app.core.settings import get_settings
from app.db import engine
from app.models import Lookup
from app.services.jobs import run_deep_enrichment_job


def enqueue_deep_research(lookup_id: str, job_id: str, version: str | None) -> str:
    settings = get_settings()
    if settings.queue_mode == "rq":
        queue = Queue("prospect-jobs", connection=Redis.from_url(settings.redis_url, socket_connect_timeout=3, socket_timeout=3))
        queue.enqueue(run_deep_enrichment_job, lookup_id, job_id, version, job_id=job_id, job_timeout=180, result_ttl=3600)
        return "queued"
    run_deep_enrichment_job(lookup_id, job_id, version)
    with Session(engine) as session:
        lookup = session.get(Lookup, lookup_id)
        return lookup.deep_status if lookup else "failed"
