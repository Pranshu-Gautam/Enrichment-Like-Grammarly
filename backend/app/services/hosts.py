import re
from urllib.parse import urlparse


def normalize_host_rule(value: str) -> str:
    value = value.strip().lower().removeprefix("*.").rstrip(".")
    if len(value) > 253 or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", value):
        raise ValueError("Use a hostname such as linkedin.com or example.com; paths and broad wildcards are not allowed.")
    return value


def allowed_page(url: str, rules: list[str]) -> bool:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password:
            return False
        host = (parsed.hostname or "").lower().rstrip(".")
        for rule in rules:
            try:
                normalized = normalize_host_rule(rule)
            except ValueError:
                continue
            if host == normalized or host.endswith("." + normalized):
                return True
    except ValueError:
        pass
    return False
