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
        if match := re.search(pattern, html_lower):
            return "shut_down", f"matched: {match.group(0)[:200]}"

    orig_domain = _domain_of(original_url)
    final_domain = _domain_of(final_url)
    if orig_domain and final_domain and orig_domain != final_domain:
        for pattern in REBRAND_HTML_PATTERNS:
            if re.search(pattern, html_lower):
                return "rebranded", f"redirected from {orig_domain} to {final_domain}"
        return "rebranded", f"redirected from {orig_domain} to {final_domain}"

    return "live", None


from bs4 import BeautifulSoup, Tag
from urllib.parse import urljoin

COA_LINK_REGEX = re.compile(r"(?i)(coa|certificate.{0,5}analysis|lab.?results|third.?party.?test)")
COA_PDF_REGEX = re.compile(r"(?i)(coa|lab|third.?party)")

COUNTRY_ALIASES = {
    "US": ["united states", "usa", r"\bus\b", "america"],
    "UK": ["united kingdom", r"\buk\b", "britain", "england"],
    "Canada": ["canada"],
    "EU": ["european union", r"\beu\b", "europe"],
    "Australia": ["australia"],
    "Germany": ["germany"],
    "France": ["france"],
    "Netherlands": ["netherlands"],
    "Switzerland": ["switzerland"],
    "Japan": ["japan"],
    "New Zealand": ["new zealand"],
    "Singapore": ["singapore"],
}

KNOWN_LABS = [
    "Janoshik",
    "Kappa Bio",
    "Simec",
    "Peak Chromatography",
    "Auxilium Bio",
    "KBPure",
    "HPLC Labs",
]

PRICE_REGEX = re.compile(r"\$(\d{1,5}(?:\.\d{2})?)")
PRODUCT_CLASS_REGEX = re.compile(r"(?i)(product|item|card)")


def extract_coa_info(html: str, base_url: str) -> dict:
    """Return {'coa_url': str|None, 'coa_pdf_count': int}.

    The matched URL must resolve to a real path (not the domain root) to
    avoid false positives from homepage anchors with empty hrefs.
    """
    soup = BeautifulSoup(html, "html.parser")
    coa_url = None
    pdf_count = 0

    for a in soup.find_all("a", href=True):
        if not isinstance(a, Tag):
            continue
        href_attr = a.get("href")
        if not isinstance(href_attr, str):
            continue
        href = href_attr
        text = (a.get_text() or "").strip()
        combined = f"{href} {text}"

        if href.lower().endswith(".pdf") and COA_PDF_REGEX.search(combined):
            pdf_count += 1
            continue

        if COA_LINK_REGEX.search(combined) and coa_url is None:
            resolved = urljoin(base_url, href)
            resolved_path = urlparse(resolved).path
            if resolved_path and resolved_path not in ("/", ""):
                coa_url = resolved

    return {"coa_url": coa_url, "coa_pdf_count": pdf_count}


def extract_shipping_countries(html: str) -> list[str]:
    """Return a deduped list of recognized country codes/names."""
    html_lower = html.lower()
    found = []
    for code, patterns in COUNTRY_ALIASES.items():
        for pattern in patterns:
            if re.search(pattern, html_lower):
                if code not in found:
                    found.append(code)
                break
    return found


def extract_price_range(html: str) -> dict:
    """Return {'min': float|None, 'max': float|None}.

    Scoped to elements whose class attribute suggests product/item/card.
    Discards outliers below $5 or above $5000. Requires at least 2 valid prices.
    """
    soup = BeautifulSoup(html, "html.parser")
    prices: list[float] = []

    for elem in soup.find_all(class_=PRODUCT_CLASS_REGEX):
        text = elem.get_text(separator=" ")
        for match in PRICE_REGEX.finditer(text):
            try:
                value = float(match.group(1))
                if 5.0 <= value <= 5000.0:
                    prices.append(value)
            except ValueError:
                continue

    if len(prices) < 2:
        return {"min": None, "max": None}

    return {"min": min(prices), "max": max(prices)}


def extract_lab_partner(html: str) -> str | None:
    """Return the first matching lab name from KNOWN_LABS, or None."""
    for lab in KNOWN_LABS:
        if re.search(re.escape(lab), html, re.IGNORECASE):
            return lab
    return None
