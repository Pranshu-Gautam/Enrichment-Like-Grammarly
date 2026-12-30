import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import pytest

# Isolate tests from developer credentials, .env files, and persistent databases.
test_directory = TemporaryDirectory(prefix="prospect-tests-")
os.environ.update(
    DATABASE_URL=f"sqlite:///{Path(test_directory.name) / 'test.db'}",
    QUEUE_MODE="inline",
    JWT_SECRET="test-secret-for-isolated-tests-only-32bytes",
    RESEARCH_MODE="demo",
    PERPLEXITY_API_KEY="",
    HUBSPOT_ACCESS_TOKEN="",
    INTEGRATION_ENCRYPTION_KEY="MtT8vW8JS4xwJ-5le_bQeYhYKbGL8aiv0Xc9OkRa8tM=",
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.settings import get_settings
from app.services.providers import ResearchProvider
from app.services import hubspot


@pytest.fixture(autouse=True)
def isolated_integrations(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "research_mode", "demo")
    monkeypatch.setattr(settings, "perplexity_api_key", "")
    monkeypatch.setattr(settings, "hubspot_access_token", "")

    def unexpected_call(*args, **kwargs):
        raise AssertionError("Tests must stub external provider and CRM calls")

    monkeypatch.setattr(ResearchProvider, "_perplexity_structured", unexpected_call)
    monkeypatch.setattr(hubspot, "_upsert_hubspot_contact", unexpected_call)
    monkeypatch.setattr(hubspot, "_create_hubspot_note", unexpected_call)
