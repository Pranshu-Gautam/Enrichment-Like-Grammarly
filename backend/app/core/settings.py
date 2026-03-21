from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Instant Prospect Lookup API"
    api_prefix: str = "/v1"
    database_url: str = "sqlite:///./prospect_lookup.db"
    redis_url: str = "redis://localhost:6379/0"
    queue_mode: str = "inline"
    jwt_secret: str = Field(default="change-me", alias="JWT_SECRET")
    jwt_expire_minutes: int = Field(default=720, alias="JWT_EXPIRE_MINUTES")
    app_base_url: str = Field(default="http://localhost:8000", alias="APP_BASE_URL")
    web_base_url: str = Field(default="http://localhost:3000", alias="WEB_BASE_URL")

    tavily_api_key: str = Field(default="", alias="TAVILY_API_KEY")
    firecrawl_api_key: str = Field(default="", alias="FIRECRAWL_API_KEY")
    peopledatalabs_api_key: str = Field(default="", alias="PEOPLEDATALABS_API_KEY")
    hunter_api_key: str = Field(default="", alias="HUNTER_API_KEY")
    hubspot_access_token: str = Field(default="", alias="HUBSPOT_ACCESS_TOKEN")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    quick_model: str = Field(default="gpt-4o-mini", alias="QUICK_MODEL")
    deep_model: str = Field(default="gpt-4o", alias="DEEP_MODEL")


@lru_cache
def get_settings() -> Settings:
    return Settings()

