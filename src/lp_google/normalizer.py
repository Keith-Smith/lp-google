from __future__ import annotations

import re
from urllib.parse import urlparse


_WWW_PREFIX_RE = re.compile(r"^www\.", re.IGNORECASE)


def normalize_url(raw_url: str) -> tuple[str, str]:
    """Normalize a URL for deduplication and extract a clean domain/host label.

    Returns:
        (normalized_key, domain)
    """
    url = (raw_url or "").strip()
    if not url:
        return "", ""

    lower = url.lower()
    if lower.startswith("android://"):
        # Google Password Manager uses android://<hash>@<package_name>/
        package = url.split("@", 1)[-1].strip("/") if "@" in url else url[10:].strip("/")
        return f"android://{package.lower()}", package.lower()

    candidate = url if "://" in url else f"https://{url}"
    parsed = urlparse(candidate)
    host = (parsed.hostname or "").lower()
    host = _WWW_PREFIX_RE.sub("", host)

    if not host:
        return lower.rstrip("/"), ""

    port = ""
    if parsed.port and not (
        (parsed.scheme == "http" and parsed.port == 80)
        or (parsed.scheme == "https" and parsed.port == 443)
    ):
        port = f":{parsed.port}"

    # Match across http/https and trailing slashes; keep non-root path if meaningful?
    # Wait: login pages often differ by /login vs /signin, while Google & LastPass
    # frequently store either root or /login. Using host+port as the primary site key
    # with normalized_url = host+port handles http://www.site.com/login vs https://site.com/.
    # Wait: for multi-tenant paths or localhost/IPs, host+port is still the right site key
    # for password manager matching (same as browser origin/eTLD+1 matching).
    return f"{host}{port}", host


def derive_name(raw_name: str, domain: str, raw_url: str) -> str:
    """Return a clean display name, falling back to domain or URL."""
    name = (raw_name or "").strip()
    if name:
        return name
    if domain:
        return domain
    return (raw_url or "").strip() or "Unnamed Entry"


def mask_password(password: str) -> str:
    """Return a safe masked representation of a password for display."""
    if not password:
        return "(empty)"
    if len(password) <= 2:
        return "*" * len(password)
    if len(password) <= 6:
        return password[0] + ("*" * (len(password) - 2)) + password[-1]
    return password[:2] + ("*" * min(len(password) - 4, 8)) + password[-2:]
