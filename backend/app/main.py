from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, health, lookups, settings
from app.core.settings import get_settings
from app.db import create_db_and_tables


settings_obj = get_settings()


def build_allowed_origins(web_base_url: str) -> list[str]:
    if settings_obj.environment == "production":
        return [web_base_url, *settings_obj.extension_origins]
    origins = {"http://localhost:3000", "http://127.0.0.1:3000", web_base_url}
    parsed = urlparse(web_base_url)
    scheme = parsed.scheme or "http"
    hostname = parsed.hostname
    port = f":{parsed.port}" if parsed.port else ""
    if hostname == "localhost":
        origins.add(f"{scheme}://127.0.0.1{port}")
    if hostname == "127.0.0.1":
        origins.add(f"{scheme}://localhost{port}")
    return sorted(origins)


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(title=settings_obj.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=build_allowed_origins(settings_obj.web_base_url),
    allow_origin_regex=r"chrome-extension://[a-p]{32}" if settings_obj.environment == "development" else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix=settings_obj.api_prefix)
app.include_router(auth.router, prefix=settings_obj.api_prefix)
app.include_router(settings.router, prefix=settings_obj.api_prefix)
app.include_router(lookups.router, prefix=settings_obj.api_prefix)
