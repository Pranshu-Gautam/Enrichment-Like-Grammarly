from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Instant Prospect Lookup API"
    api_prefix: str = "/v1"
    database_url: str = "sqlite:///./prospect_lookup.db"
    redis_url: str = "redis://localhost:6379/0"
    queue_mode: str = "inline"
    research_mode: Literal["demo", "live"] = Field(default="live", alias="RESEARCH_MODE")
    environment: Literal["development", "production"] = "development"
    integration_encryption_key: str = ""
    extension_origins: list[str] = []
    max_lookups_per_day: int = Field(default=100, ge=1, le=10000)
    jwt_secret: str = Field(default="change-me", alias="JWT_SECRET")
    jwt_expire_minutes: int = Field(default=60, alias="JWT_EXPIRE_MINUTES")
    app_base_url: str = Field(default="http://127.0.0.1:8000", alias="APP_BASE_URL")
    web_base_url: str = Field(default="http://127.0.0.1:3000", alias="WEB_BASE_URL")

    perplexity_api_key: str = Field(default="", alias="PERPLEXITY_API_KEY")
    perplexity_api_base: str = Field(default="https://api.perplexity.ai", alias="PERPLEXITY_API_BASE")
    perplexity_quick_preset: str = Field(default="pro-search", alias="PERPLEXITY_QUICK_PRESET")
    perplexity_deep_preset: str = Field(default="pro-search", alias="PERPLEXITY_DEEP_PRESET")
    hubspot_access_token: str = Field(default="", alias="HUBSPOT_ACCESS_TOKEN")

    @model_validator(mode="after")
    def production_requirements(self) -> "Settings":
        if self.environment == "production":
            if len(self.jwt_secret) < 32 or "change-me" in self.jwt_secret:
                raise ValueError("Production requires a strong JWT_SECRET of at least 32 characters.")
            if not self.integration_encryption_key:
                raise ValueError("Production requires INTEGRATION_ENCRYPTION_KEY.")
            if not self.web_base_url.startswith("https://"):
                raise ValueError("Production requires an HTTPS WEB_BASE_URL.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
