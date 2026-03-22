from sqlmodel import Session

from redis import Redis
from rq import Queue

from app.core.settings import get_settings
from app.db import engine
from app.models import Lookup
from app.services.jobs import run_deep_enrichment_job


def enqueue_deep_research(lookup_id: str) -> tuple[str, str]:
    settings = get_settings()
    if settings.queue_mode == "rq":
        redis_conn = Redis.from_url(settings.redis_url)
        queue = Queue("prospect-jobs", connection=redis_conn)
        job = queue.enqueue(run_deep_enrichment_job, lookup_id, job_timeout=300)
        return "queued", job.id
    run_deep_enrichment_job(lookup_id)
    with Session(engine) as session:
        lookup = session.get(Lookup, lookup_id)
        return (lookup.deep_status if lookup else "completed"), "inline"
