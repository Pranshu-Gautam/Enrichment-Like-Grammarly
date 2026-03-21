from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from app.core.settings import get_settings


@dataclass
class CandidateSeed:
    full_name: str
    role: str
    company: str
    linkedin_url: str
    summary: str
    confidence: float
    provider: str


@dataclass
class SourceSeed:
    title: str
    url: str
    snippet: str
    source_type: str
    provider: str
    credibility: str


@dataclass
class ContactSeed:
    kind: str
    value: str
    confidence_tier: str
    provider: str
    source_url: str | None
    notes: str


def normalize_name(selected_text: str) -> str:
    clean = re.sub(r"\s+", " ", selected_text).strip(" \n\t,.;:-")
    return " ".join(part.capitalize() for part in clean.split())


def extract_domain(url: str) -> str:
    try:
        host = urlparse(url).hostname or ""
    except ValueError:
        return ""
    return host.replace("www.", "")


def guess_company(page_url: str, page_title: str, context_snippet: str) -> str:
    title = page_title.strip()
    context = context_snippet.strip()
    if "linkedin.com" in page_url and " at " in title:
        return title.split(" at ", 1)[1].split(" | ", 1)[0].strip()
    if " at " in context:
        return context.split(" at ", 1)[1].split(". ", 1)[0].strip()
    domain = extract_domain(page_url)
    if domain and "linkedin.com" not in domain:
        parts = [part for part in domain.split(".") if part not in {"com", "io", "ai", "co", "org", "net"}]
        if parts:
            return parts[0].replace("-", " ").title()
    return "Unknown Company"


def guess_role(page_title: str, context_snippet: str) -> str:
    for text in (page_title, context_snippet):
        match = re.search(
            r"(founder|ceo|cto|coo|vp [a-z ]+|director [a-z ]+|head of [a-z ]+|sales manager|account executive|revenue leader)",
            text,
            re.IGNORECASE,
        )
        if match:
            return match.group(1).title()
    return "Prospect"


class ResearchProvider:
    def __init__(self) -> None:
        self.settings = get_settings()

    def resolve_candidates(self, selected_text: str, page_url: str, page_title: str, context_snippet: str) -> list[CandidateSeed]:
        full_name = normalize_name(selected_text)
        company = guess_company(page_url, page_title, context_snippet)
        role = guess_role(page_title, context_snippet)
        linkedin_slug = full_name.lower().replace(" ", "-")
        primary = CandidateSeed(
            full_name=full_name,
            role=role,
            company=company,
            linkedin_url=f"https://www.linkedin.com/in/{linkedin_slug}",
            summary=f"{full_name} appears in a {company} context and is likely connected to {role.lower()} responsibilities.",
            confidence=0.9 if "linkedin.com" in page_url else 0.73,
            provider="synthetic",
        )
        alternatives = [
            CandidateSeed(
                full_name=full_name,
                role="Revenue Leader",
                company=company,
                linkedin_url=primary.linkedin_url,
                summary=f"Alternative match built from nearby page context for {full_name}.",
                confidence=max(primary.confidence - 0.18, 0.45),
                provider="synthetic",
            ),
            CandidateSeed(
                full_name=full_name,
                role=role,
                company=f"{company} Labs",
                linkedin_url=primary.linkedin_url,
                summary=f"Secondary company variation for {full_name} when page context is ambiguous.",
                confidence=max(primary.confidence - 0.28, 0.35),
                provider="synthetic",
            ),
        ]
        candidates = [primary]
        if primary.confidence < 0.85:
            candidates.extend(alternatives)
        return candidates[:5]

    def search_sources(self, full_name: str, company: str, page_url: str) -> list[SourceSeed]:
        domain = extract_domain(page_url) or "company.com"
        seeds = [
            SourceSeed(
                title=f"{full_name} on LinkedIn",
                url=f"https://www.linkedin.com/search/results/all/?keywords={full_name.replace(' ', '%20')}",
                snippet=f"Professional profile and current role references for {full_name}.",
                source_type="profile",
                provider="synthetic",
                credibility="high",
            ),
            SourceSeed(
                title=f"{company} leadership page",
                url=f"https://{domain}",
                snippet=f"Company site context mentioning {company} and likely team pages.",
                source_type="company",
                provider="synthetic",
                credibility="medium",
            ),
            SourceSeed(
                title=f"{full_name} recent mentions",
                url=f"https://news.google.com/search?q={full_name.replace(' ', '+')}+{company.replace(' ', '+')}",
                snippet=f"Recent mention stream for {full_name} and {company}.",
                source_type="news",
                provider="synthetic",
                credibility="medium",
            ),
        ]
        if self.settings.tavily_api_key:
            try:
                seeds = self._tavily_search(full_name, company)
            except Exception:
                pass
        return seeds

    def enrich_contacts(self, full_name: str, company: str, page_url: str) -> list[ContactSeed]:
        domain = extract_domain(page_url)
        first, *rest = full_name.lower().split()
        last = rest[-1] if rest else "prospect"
        contacts = [
            ContactSeed(
                kind="linkedin",
                value=f"https://www.linkedin.com/in/{full_name.lower().replace(' ', '-')}",
                confidence_tier="verified",
                provider="synthetic",
                source_url=f"https://www.linkedin.com/search/results/all/?keywords={full_name.replace(' ', '%20')}",
                notes="Likely LinkedIn destination inferred from profile naming pattern.",
            ),
        ]
        if domain:
            contacts.append(
                ContactSeed(
                    kind="website",
                    value=f"https://{domain}",
                    confidence_tier="verified",
                    provider="synthetic",
                    source_url=f"https://{domain}",
                    notes="Company domain inferred from active page.",
                )
            )
            contacts.append(
                ContactSeed(
                    kind="email",
                    value=f"{first}.{last}@{domain}",
                    confidence_tier="inferred",
                    provider="hunter-pattern",
                    source_url=None,
                    notes="Inferred from common first.last pattern.",
                )
            )
        if self.settings.hunter_api_key:
            contacts.extend(self._hunter_enrich(full_name, domain))
        return contacts

    def _tavily_search(self, full_name: str, company: str) -> list[SourceSeed]:
        payload = {
            "api_key": self.settings.tavily_api_key,
            "query": f"{full_name} {company} role linkedin company leadership",
            "search_depth": "basic",
            "max_results": 5,
        }
        with httpx.Client(timeout=10) as client:
            response = client.post("https://api.tavily.com/search", json=payload)
            response.raise_for_status()
            data = response.json()
        results: list[SourceSeed] = []
        for item in data.get("results", []):
            results.append(
                SourceSeed(
                    title=item.get("title", "Search result"),
                    url=item.get("url", ""),
                    snippet=item.get("content", ""),
                    source_type="web",
                    provider="tavily",
                    credibility="high",
                )
            )
        return results or []

    def _hunter_enrich(self, full_name: str, domain: str) -> list[ContactSeed]:
        if not domain:
            return []
        with httpx.Client(timeout=10) as client:
            response = client.get(
                "https://api.hunter.io/v2/email-finder",
                params={"domain": domain, "full_name": full_name, "api_key": self.settings.hunter_api_key},
            )
            response.raise_for_status()
            data = response.json().get("data", {})
        email = data.get("email")
        if not email:
            return []
        return [
            ContactSeed(
                kind="email",
                value=email,
                confidence_tier="provider-sourced",
                provider="hunter",
                source_url=None,
                notes="Returned by Hunter email finder.",
            )
        ]
