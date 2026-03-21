from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, health, lookups, settings
from app.core.settings import get_settings
from app.db import create_db_and_tables


settings_obj = get_settings()


def allowed_web_origins() -> list[str]:
    configured = settings_obj.web_base_url.rstrip("/")
    return sorted(
        {
            configured,
            configured.replace("://localhost", "://127.0.0.1"),
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        }
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(title=settings_obj.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_web_origins(),
    allow_origin_regex=r"chrome-extension://.*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix=settings_obj.api_prefix)
app.include_router(auth.router, prefix=settings_obj.api_prefix)
app.include_router(settings.router, prefix=settings_obj.api_prefix)
app.include_router(lookups.router, prefix=settings_obj.api_prefix)
