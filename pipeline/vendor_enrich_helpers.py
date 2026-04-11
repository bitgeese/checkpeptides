"""Pure-function helpers for vendor enrichment.

These are separated from modal_enrich.py so they can be unit-tested locally
without pulling in Modal, crawl4ai, or playwright.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

PARKING_URL_PATTERNS = [
    "godaddy.com/forsale",
    "sedo.com/search",
    "afternic.com",
    "dan.com/buy-domain",
    "undeveloped.com",
]

SHUTDOWN_HTML_PATTERNS = [
    r"discontinued all (?:product )?sales?",
    r"voluntarily (?:closed|shut down|ceased)",
    r"ceased operations",
    r"no longer (?:operating|in business)",
    r"company has closed",
]

FOR_SALE_HTML_PATTERNS = [
    r"domain (?:is |)for sale",
    r"buy this domain",
    r"this domain may be for sale",
]

REBRAND_HTML_PATTERNS = [
    r"coming soon",
    r"we have moved to",
    r"now known as",
]


def _domain_of(url: str) -> str:
    try:
        host = urlparse(url).hostname or ""
        return host.lower().removeprefix("www.")
    except Exception:
        return ""


def detect_operational_status(
    html: str,
    final_url: str,
    original_url: str,
    http_status: int,
) -> tuple[str, str | None]:
    """Classify vendor website state from the crawl response.

    Returns (status, reason) where status is one of:
      live, shut_down, for_sale, rebranded, login_gated, unknown
    reason is a short (<=200 char) string describing the matched signal, or None if live.
    """
    if http_status in (401, 403):
        return "login_gated", f"HTTP {http_status}"

    if http_status >= 500 or not html or len(html) < 500:
        return "unknown", f"HTTP {http_status}, body {len(html)} bytes"

    html_lower = html.lower()

    for pattern in PARKING_URL_PATTERNS:
        if pattern in final_url.lower():
            return "for_sale", f"redirects to parking page: {pattern}"

    for pattern in FOR_SALE_HTML_PATTERNS:
        if re.search(pattern, html_lower):
            return "for_sale", f"matched pattern: {pattern}"

    for pattern in SHUTDOWN_HTML_PATTERNS:
        if re.search(pattern, html_lower):
            match = re.search(pattern, html_lower)
            return "shut_down", f"matched: {match.group(0)[:200]}"

    orig_domain = _domain_of(original_url)
    final_domain = _domain_of(final_url)
    if orig_domain and final_domain and orig_domain != final_domain:
        for pattern in REBRAND_HTML_PATTERNS:
            if re.search(pattern, html_lower):
                return "rebranded", f"redirected from {orig_domain} to {final_domain}"
        return "rebranded", f"redirected from {orig_domain} to {final_domain}"

    return "live", None
