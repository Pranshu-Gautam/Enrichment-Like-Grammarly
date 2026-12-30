from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Instant Prospect Lookup API"
    api_prefix: str = "/v1"
    database_url: str = "sqlite:///./prospect_lookup.db"
    redis_url: str = "redis://localhost:6379/0"
    queue_mode: str = "inline"
    research_mode: Literal["demo", "live"] = Field(default="live", alias="RESEARCH_MODE")
    jwt_secret: str = Field(default="change-me", alias="JWT_SECRET")
    jwt_expire_minutes: int = Field(default=720, alias="JWT_EXPIRE_MINUTES")
    app_base_url: str = Field(default="http://127.0.0.1:8000", alias="APP_BASE_URL")
    web_base_url: str = Field(default="http://127.0.0.1:3000", alias="WEB_BASE_URL")

    perplexity_api_key: str = Field(default="", alias="PERPLEXITY_API_KEY")
    perplexity_api_base: str = Field(default="https://api.perplexity.ai", alias="PERPLEXITY_API_BASE")
    perplexity_quick_preset: str = Field(default="pro-search", alias="PERPLEXITY_QUICK_PRESET")
    perplexity_deep_preset: str = Field(default="pro-search", alias="PERPLEXITY_DEEP_PRESET")
    hubspot_access_token: str = Field(default="", alias="HUBSPOT_ACCESS_TOKEN")


@lru_cache
def get_settings() -> Settings:
    return Settings()
