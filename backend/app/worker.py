from redis import Redis
from rq import Connection, Worker

from app.core.settings import get_settings
from app.db import create_db_and_tables


def main() -> None:
    settings = get_settings()
    create_db_and_tables()
    with Connection(Redis.from_url(settings.redis_url)):
        worker = Worker(["prospect-jobs"])
        worker.work()


if __name__ == "__main__":
    main()
