from collections.abc import Generator

from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy import event
from alembic.migration import MigrationContext
from alembic.config import Config
from alembic.script import ScriptDirectory
from pathlib import Path

from app.core.settings import get_settings


settings = get_settings()

engine_kwargs: dict[str, object] = {"echo": False}
if settings.database_url.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(settings.database_url, **engine_kwargs)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")


def create_db_and_tables() -> None:
    if settings.environment == "production":
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        head = ScriptDirectory.from_config(config).get_current_head()
        with engine.connect() as connection:
            if MigrationContext.configure(connection).get_current_revision() != head:
                raise RuntimeError("Run alembic -c backend/alembic.ini upgrade head before starting production.")
        return
    SQLModel.metadata.create_all(engine)


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
