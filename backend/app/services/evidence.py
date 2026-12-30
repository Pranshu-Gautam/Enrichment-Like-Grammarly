"""Match citations to retrieved snippets; matching is not fact verification."""
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    source_url: str = Field(max_length=2048)
    quote: str = Field(max_length=2000)


class Claim(BaseModel):
    category: str = Field(max_length=80)
    title: str = Field(max_length=200)
    detail: str = Field(max_length=5000)
    is_hypothesis: bool = False
    evidence: list[Evidence] = Field(default_factory=list, max_length=8)
    evidence_status: Literal["source_matched", "unsupported", "hypothesis", "demo"] = "unsupported"


EVIDENCE_SCHEMA = {
    "type": "array", "maxItems": 8, "items": {
        "type": "object", "additionalProperties": False,
        "required": ["source_url", "quote"],
        "properties": {"source_url": {"type": "string"}, "quote": {"type": "string"}},
    },
}


def safe_url(value: str) -> str:
    try:
        parsed = urlparse(value)
        if parsed.scheme in {"https", "http"} and parsed.hostname and not parsed.username and not parsed.password:
            return value
    except ValueError:
        pass
    return ""


def match_claims(raw: list[dict], sources: list, *, demo: bool = False) -> list[dict]:
    by_url = {source.url: source for source in sources if safe_url(source.url)}
    results = []
    for item in raw[:40]:
        claim = Claim.model_validate(item)
        accepted = []
        for evidence in claim.evidence:
            source = by_url.get(evidence.source_url)
            quote = " ".join(evidence.quote.split())
            snippet = " ".join(source.snippet.split()) if source else ""
            if source and len(quote) >= 12 and quote in snippet:
                accepted.append(evidence)
        claim.evidence = accepted
        claim.evidence_status = "demo" if demo else "hypothesis" if claim.is_hypothesis else "source_matched" if accepted else "unsupported"
        results.append(claim.model_dump())
    return results


def source_metadata(sources: list) -> list[dict]:
    now = datetime.now(timezone.utc).isoformat()
    return [{"url": s.url, "publisher": urlparse(s.url).hostname, "published_at": getattr(s, "published_at", None), "retrieved_at": now} for s in sources]
