from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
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


@dataclass
class QuickResearchSeed:
    summary: str
    role: str
    company: str
    linkedin_url: str
    recent_signals: list[str]
    talking_points: list[str]
    findings: list[dict[str, object]]
    contacts: list[ContactSeed]
    sources: list[SourceSeed]
    source_mode: str


@dataclass
class DeepResearchSeed:
    dossier: dict[str, object]
    sources: list[SourceSeed]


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


def guess_linkedin_url(full_name: str) -> str:
    return f"https://www.linkedin.com/in/{full_name.lower().replace(' ', '-')}"


def normalize_confidence(value: Any, default: float) -> float:
    try:
        normalized = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(normalized, 0.99))


def normalize_confidence_tier(value: str) -> str:
    lowered = (value or "").strip().lower()
    if lowered in {"verified", "provider-sourced", "inferred"}:
        return lowered
    return "verified"


class ResearchProvider:
    def __init__(self) -> None:
        self.settings = get_settings()

    def resolve_candidates(self, selected_text: str, page_url: str, page_title: str, context_snippet: str) -> list[CandidateSeed]:
        if not self.settings.perplexity_api_key:
            return self._synthetic_candidates(selected_text, page_url, page_title, context_snippet)

        full_name = normalize_name(selected_text)
        company_hint = guess_company(page_url, page_title, context_snippet)
        role_hint = guess_role(page_title, context_snippet)
        prompt = (
            "Resolve the highlighted person into the best candidate matches for sales prospecting.\n"
            "Use web search and return up to 5 candidates.\n"
            "Do not invent people.\n\n"
            f"Highlighted text: {selected_text}\n"
            f"Normalized name: {full_name}\n"
            f"Page URL: {page_url}\n"
            f"Page title: {page_title}\n"
            f"Context snippet: {context_snippet}\n"
            f"Role hint: {role_hint}\n"
            f"Company hint: {company_hint}\n"
        )
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["candidates"],
            "properties": {
                "candidates": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 5,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["full_name", "role", "company", "linkedin_url", "summary", "confidence"],
                        "properties": {
                            "full_name": {"type": "string"},
                            "role": {"type": "string"},
                            "company": {"type": "string"},
                            "linkedin_url": {"type": "string"},
                            "summary": {"type": "string"},
                            "confidence": {"type": "number"},
                        },
                    },
                }
            },
        }
        payload, _ = self._perplexity_structured(
            prompt=prompt,
            schema_name="resolve_candidates",
            schema=schema,
            preset=self.settings.perplexity_quick_preset,
            max_output_tokens=1200,
        )
        candidates: list[CandidateSeed] = []
        for item in payload.get("candidates", [])[:5]:
            resolved_name = normalize_name(item.get("full_name") or full_name)
            candidates.append(
                CandidateSeed(
                    full_name=resolved_name,
                    role=(item.get("role") or role_hint or "Prospect").strip(),
                    company=(item.get("company") or company_hint or "Unknown Company").strip(),
                    linkedin_url=(item.get("linkedin_url") or guess_linkedin_url(resolved_name)).strip(),
                    summary=(item.get("summary") or f"Best candidate match for {resolved_name}.").strip(),
                    confidence=normalize_confidence(item.get("confidence"), 0.74),
                    provider="perplexity",
                )
            )
        return candidates or self._synthetic_candidates(selected_text, page_url, page_title, context_snippet)

    def search_sources(self, full_name: str, company: str, page_url: str) -> list[SourceSeed]:
        return self._synthetic_sources(full_name, company, page_url)

    def enrich_contacts(self, full_name: str, company: str, page_url: str) -> list[ContactSeed]:
        return self._synthetic_contacts(full_name, guess_linkedin_url(full_name), page_url)

    def build_quick_research(
        self,
        full_name: str,
        role: str,
        company: str,
        linkedin_url: str,
        page_url: str,
        page_title: str,
        context_snippet: str,
    ) -> QuickResearchSeed:
        if not self.settings.perplexity_api_key:
            return self._synthetic_quick_research(full_name, role, company, linkedin_url, page_url)

        prompt = (
            "Build a quick sales brief for the resolved prospect.\n"
            "Use web search.\n"
            "Keep the answer factual and grounded.\n"
            "Do not invent emails or phone numbers.\n\n"
            f"Prospect name: {full_name}\n"
            f"Current role guess: {role}\n"
            f"Current company guess: {company}\n"
            f"LinkedIn guess: {linkedin_url}\n"
            f"Page URL: {page_url}\n"
            f"Page title: {page_title}\n"
            f"Context snippet: {context_snippet}\n"
        )
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["summary", "role", "company", "linkedin_url", "recent_signals", "talking_points", "contacts", "findings"],
            "properties": {
                "summary": {"type": "string"},
                "role": {"type": "string"},
                "company": {"type": "string"},
                "linkedin_url": {"type": "string"},
                "recent_signals": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
                "talking_points": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
                "contacts": {
                    "type": "array",
                    "maxItems": 6,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["kind", "value", "confidence_tier", "notes"],
                        "properties": {
                            "kind": {"type": "string"},
                            "value": {"type": "string"},
                            "confidence_tier": {"type": "string", "enum": ["verified", "provider-sourced", "inferred"]},
                            "notes": {"type": "string"},
                        },
                    },
                },
                "findings": {
                    "type": "array",
                    "maxItems": 5,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["category", "title", "detail"],
                        "properties": {
                            "category": {"type": "string"},
                            "title": {"type": "string"},
                            "detail": {"type": "string"},
                        },
                    },
                },
            },
        }
        payload, search_results = self._perplexity_structured(
            prompt=prompt,
            schema_name="quick_prospect_brief",
            schema=schema,
            preset=self.settings.perplexity_quick_preset,
            max_output_tokens=1800,
        )
        sources = self._source_seeds_from_results(search_results, page_url)
        contacts = self._normalize_contacts(
            payload.get("contacts", []),
            sources=sources,
            full_name=full_name,
            linkedin_url=payload.get("linkedin_url") or linkedin_url,
            fallback_page_url=page_url,
        )
        citation_urls = [source.url for source in sources[:3]] or [page_url]
        findings = [
            {
                "category": str(item.get("category") or "insight"),
                "title": str(item.get("title") or "Prospect insight"),
                "detail": str(item.get("detail") or ""),
                "citations_json": citation_urls,
            }
            for item in payload.get("findings", [])
            if str(item.get("detail") or "").strip()
        ]
        talking_points = [str(item).strip() for item in payload.get("talking_points", []) if str(item).strip()]
        if not talking_points:
            talking_points = [finding["detail"] for finding in findings[:3]]
        recent_signals = [str(item).strip() for item in payload.get("recent_signals", []) if str(item).strip()]
        if not recent_signals:
            recent_signals = [source.title for source in sources[:3]]
        return QuickResearchSeed(
            summary=str(payload.get("summary") or f"{full_name} appears to work at {company}.").strip(),
            role=str(payload.get("role") or role or "Prospect").strip(),
            company=str(payload.get("company") or company or "Unknown Company").strip(),
            linkedin_url=str(payload.get("linkedin_url") or linkedin_url or guess_linkedin_url(full_name)).strip(),
            recent_signals=recent_signals[:5],
            talking_points=talking_points[:5],
            findings=findings[:5],
            contacts=contacts,
            sources=sources,
            source_mode="perplexity",
        )

    def build_deep_research(
        self,
        full_name: str,
        role: str,
        company: str,
        linkedin_url: str,
        page_url: str,
        page_title: str,
        context_snippet: str,
        quick_summary: str,
        contacts: list[ContactSeed],
    ) -> DeepResearchSeed:
        if not self.settings.perplexity_api_key:
            return self._synthetic_deep_research(full_name, role, company, quick_summary, contacts)

        prompt = (
            "Build a deeper sales dossier for the selected prospect.\n"
            "Use web search.\n"
            "Stay grounded and concise.\n"
            "Do not invent prior jobs, pain points, or relationship history.\n\n"
            f"Prospect name: {full_name}\n"
            f"Role: {role}\n"
            f"Company: {company}\n"
            f"LinkedIn URL: {linkedin_url}\n"
            f"Page URL: {page_url}\n"
            f"Page title: {page_title}\n"
            f"Context snippet: {context_snippet}\n"
            f"Quick summary: {quick_summary}\n"
            f"Known contact methods: {', '.join(contact.value for contact in contacts[:4])}\n"
        )
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["headline", "career_timeline", "likely_priorities", "pain_points", "relationship_signals", "recommended_outreach", "contact_strategy"],
            "properties": {
                "headline": {"type": "string"},
                "career_timeline": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
                "likely_priorities": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
                "pain_points": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
                "relationship_signals": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
                "recommended_outreach": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
                "contact_strategy": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["primary", "fallback"],
                    "properties": {
                        "primary": {"type": "array", "maxItems": 4, "items": {"type": "string"}},
                        "fallback": {"type": "array", "maxItems": 4, "items": {"type": "string"}},
                    },
                },
            },
        }
        payload, search_results = self._perplexity_structured(
            prompt=prompt,
            schema_name="deep_prospect_dossier",
            schema=schema,
            preset=self.settings.perplexity_deep_preset,
            max_output_tokens=2200,
        )
        dossier = {
            "headline": str(payload.get("headline") or f"Dossier for {full_name}").strip(),
            "career_timeline": self._clean_string_list(payload.get("career_timeline"), limit=5),
            "likely_priorities": self._clean_string_list(payload.get("likely_priorities"), limit=5),
            "pain_points": self._clean_string_list(payload.get("pain_points"), limit=5),
            "relationship_signals": self._clean_string_list(payload.get("relationship_signals"), limit=5),
            "recommended_outreach": self._clean_string_list(payload.get("recommended_outreach"), limit=5),
            "contact_strategy": {
                "primary": self._clean_string_list(payload.get("contact_strategy", {}).get("primary"), limit=4),
                "fallback": self._clean_string_list(payload.get("contact_strategy", {}).get("fallback"), limit=4),
            },
        }
        return DeepResearchSeed(dossier=dossier, sources=self._source_seeds_from_results(search_results, page_url))

    def _perplexity_structured(
        self,
        *,
        prompt: str,
        schema_name: str,
        schema: dict[str, Any],
        preset: str,
        max_output_tokens: int,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        headers = {
            "Authorization": f"Bearer {self.settings.perplexity_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "preset": preset,
            "input": prompt,
            "max_output_tokens": max_output_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "schema": schema},
            },
        }
        with httpx.Client(timeout=60) as client:
            response = client.post(f"{self.settings.perplexity_api_base.rstrip('/')}/v1/responses", headers=headers, json=payload)
            response.raise_for_status()
            raw = response.json()
        output_text = self._extract_output_text(raw)
        if not output_text:
            raise ValueError("Perplexity returned no structured output text")
        data = json.loads(output_text)
        if not isinstance(data, dict):
            raise ValueError("Perplexity structured response was not a JSON object")
        return data, self._extract_search_results(raw)

    def _extract_output_text(self, payload: dict[str, Any]) -> str:
        text_parts: list[str] = []
        for item in payload.get("output", []):
            if not isinstance(item, dict):
                continue
            for content in item.get("content", []):
                if isinstance(content, dict) and content.get("type") == "output_text":
                    text_parts.append(str(content.get("text") or ""))
        return "\n".join(part for part in text_parts if part).strip()

    def _extract_search_results(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        if isinstance(payload.get("search_results"), list):
            collected.extend(item for item in payload["search_results"] if isinstance(item, dict))
        for item in payload.get("output", []):
            if isinstance(item, dict) and isinstance(item.get("results"), list):
                collected.extend(result for result in item["results"] if isinstance(result, dict))
        return collected

    def _source_seeds_from_results(self, results: list[dict[str, Any]], fallback_page_url: str) -> list[SourceSeed]:
        deduped: list[SourceSeed] = []
        seen_urls: set[str] = set()
        for item in results[:8]:
            url = str(item.get("url") or "").strip()
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            deduped.append(
                SourceSeed(
                    title=str(item.get("title") or "Search result").strip(),
                    url=url,
                    snippet=str(item.get("snippet") or "").strip(),
                    source_type=str(item.get("source") or "web").strip() or "web",
                    provider="perplexity",
                    credibility="high" if url.startswith("https://") else "medium",
                )
            )
        if not deduped and fallback_page_url:
            deduped.append(
                SourceSeed(
                    title="Active page context",
                    url=fallback_page_url,
                    snippet="Fallback source from the page where the lookup started.",
                    source_type="page",
                    provider="synthetic",
                    credibility="medium",
                )
            )
        return deduped

    def _normalize_contacts(
        self,
        raw_contacts: list[dict[str, Any]],
        *,
        sources: list[SourceSeed],
        full_name: str,
        linkedin_url: str,
        fallback_page_url: str,
    ) -> list[ContactSeed]:
        contacts: list[ContactSeed] = []
        source_urls = [source.url for source in sources]
        for item in raw_contacts:
            kind = str(item.get("kind") or "").strip().lower()
            value = str(item.get("value") or "").strip()
            if not kind or not value:
                continue
            contacts.append(
                ContactSeed(
                    kind=kind,
                    value=value,
                    confidence_tier=normalize_confidence_tier(str(item.get("confidence_tier") or "verified")),
                    provider="perplexity",
                    source_url=source_urls[0] if source_urls else None,
                    notes=str(item.get("notes") or "Returned by Perplexity research.").strip(),
                )
            )

        primary_linkedin = (linkedin_url or guess_linkedin_url(full_name)).strip()
        if primary_linkedin:
            contacts.append(
                ContactSeed(
                    kind="linkedin",
                    value=primary_linkedin,
                    confidence_tier="verified",
                    provider="perplexity",
                    source_url=primary_linkedin,
                    notes="LinkedIn profile or profile candidate identified during research.",
                )
            )

        website_url = self._primary_company_website(sources, fallback_page_url)
        if website_url:
            contacts.append(
                ContactSeed(
                    kind="website",
                    value=website_url,
                    confidence_tier="verified",
                    provider="perplexity",
                    source_url=website_url,
                    notes="Company website found in research sources.",
                )
            )
            inferred_email = self._inferred_email(full_name, website_url)
            if inferred_email:
                contacts.append(
                    ContactSeed(
                        kind="email",
                        value=inferred_email,
                        confidence_tier="inferred",
                        provider="pattern",
                        source_url=website_url,
                        notes="Inferred locally from the company domain using a first.last pattern.",
                    )
                )
        return self._dedupe_contacts(contacts)

    def _primary_company_website(self, sources: list[SourceSeed], fallback_page_url: str) -> str:
        for source in sources:
            domain = extract_domain(source.url)
            if domain and "linkedin.com" not in domain:
                return source.url
        fallback_domain = extract_domain(fallback_page_url)
        if fallback_domain and "linkedin.com" not in fallback_domain:
            return fallback_page_url
        return ""

    def _inferred_email(self, full_name: str, website_url: str) -> str:
        domain = extract_domain(website_url)
        parts = [part for part in full_name.lower().split() if part]
        if not domain or len(parts) < 2:
            return ""
        return f"{parts[0]}.{parts[-1]}@{domain}"

    def _dedupe_contacts(self, contacts: list[ContactSeed]) -> list[ContactSeed]:
        deduped: list[ContactSeed] = []
        seen: set[tuple[str, str]] = set()
        for contact in contacts:
            key = (contact.kind.lower(), contact.value.lower())
            if not contact.value or key in seen:
                continue
            seen.add(key)
            deduped.append(contact)
        return deduped[:8]

    def _clean_string_list(self, value: Any, *, limit: int) -> list[str]:
        if not isinstance(value, list):
            return []
        cleaned = [str(item).strip() for item in value if str(item).strip()]
        return cleaned[:limit]

    def _synthetic_candidates(self, selected_text: str, page_url: str, page_title: str, context_snippet: str) -> list[CandidateSeed]:
        full_name = normalize_name(selected_text)
        company = guess_company(page_url, page_title, context_snippet)
        role = guess_role(page_title, context_snippet)
        primary = CandidateSeed(
            full_name=full_name,
            role=role,
            company=company,
            linkedin_url=guess_linkedin_url(full_name),
            summary=f"{full_name} appears in a {company} context and is likely connected to {role.lower()} responsibilities.",
            confidence=0.9 if "linkedin.com" in page_url else 0.73,
            provider="synthetic",
        )
        if primary.confidence >= 0.85:
            return [primary]
        return [
            primary,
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

    def _synthetic_sources(self, full_name: str, company: str, page_url: str) -> list[SourceSeed]:
        domain = extract_domain(page_url) or "company.com"
        return [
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

    def _synthetic_contacts(self, full_name: str, linkedin_url: str, page_url: str) -> list[ContactSeed]:
        contacts = [
            ContactSeed(
                kind="linkedin",
                value=linkedin_url,
                confidence_tier="verified",
                provider="synthetic",
                source_url=linkedin_url,
                notes="Profile destination inferred from the highlighted prospect name.",
            )
        ]
        website_url = self._primary_company_website([], page_url)
        if website_url:
            contacts.append(
                ContactSeed(
                    kind="website",
                    value=website_url,
                    confidence_tier="verified",
                    provider="synthetic",
                    source_url=website_url,
                    notes="Company domain inferred from the active page.",
                )
            )
            inferred_email = self._inferred_email(full_name, website_url)
            if inferred_email:
                contacts.append(
                    ContactSeed(
                        kind="email",
                        value=inferred_email,
                        confidence_tier="inferred",
                        provider="pattern",
                        source_url=website_url,
                        notes="Inferred locally from the company domain.",
                    )
                )
        return contacts

    def _synthetic_quick_research(
        self,
        full_name: str,
        role: str,
        company: str,
        linkedin_url: str,
        page_url: str,
    ) -> QuickResearchSeed:
        sources = self._synthetic_sources(full_name, company, page_url)
        contacts = self._synthetic_contacts(full_name, linkedin_url, page_url)
        citation_urls = [source.url for source in sources[:2]]
        findings = [
            {
                "category": "role",
                "title": "Current role context",
                "detail": f"{full_name} appears aligned with {role or 'sales'} responsibilities at {company or 'the current company context'}.",
                "citations_json": citation_urls,
            },
            {
                "category": "outreach",
                "title": "Suggested opener",
                "detail": f"Open with {company}'s current growth motion and tie the message to {role or 'their team'} priorities.",
                "citations_json": citation_urls,
            },
            {
                "category": "contact",
                "title": "Contact coverage",
                "detail": f"Collected {len(contacts)} contact points across verified and inferred tiers.",
                "citations_json": [contact.source_url for contact in contacts if contact.source_url][:2],
            },
        ]
        return QuickResearchSeed(
            summary=f"{full_name} is the current best match for this lookup, likely working as {role or 'a prospect'} at {company or 'the company in context'}.",
            role=role,
            company=company,
            linkedin_url=linkedin_url,
            recent_signals=[source.title for source in sources[:3]],
            talking_points=[finding["detail"] for finding in findings],
            findings=findings,
            contacts=contacts,
            sources=sources,
            source_mode="synthetic",
        )

    def _synthetic_deep_research(
        self,
        full_name: str,
        role: str,
        company: str,
        quick_summary: str,
        contacts: list[ContactSeed],
    ) -> DeepResearchSeed:
        dossier = {
            "headline": f"Dossier for {full_name}",
            "career_timeline": [
                f"Current known context: {role or 'Prospect'} at {company or 'Unknown Company'}.",
                "Prior roles require live research once a Perplexity API key is configured.",
            ],
            "likely_priorities": [
                f"Improve outcomes for the {role or 'go-to-market'} function.",
                "Reduce manual prospecting and improve conversion quality.",
                quick_summary,
            ],
            "pain_points": [
                "Fragmented prospect research across multiple tabs.",
                "Unclear source provenance in manual workflows.",
                "Slow handoff from enrichment to CRM action.",
            ],
            "relationship_signals": [contact.value for contact in contacts[:3]],
            "recommended_outreach": [
                f"Reference {company} directly and tie the opener to {role or 'their'} priorities.",
                "Lead with source-backed context from the quick brief.",
                "Use verified contact paths before inferred patterns.",
            ],
            "contact_strategy": {
                "primary": [contact.value for contact in contacts if contact.confidence_tier == "verified"][:3],
                "fallback": [contact.value for contact in contacts if contact.confidence_tier == "inferred"][:2],
            },
        }
        return DeepResearchSeed(dossier=dossier, sources=[])
