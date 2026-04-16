"""Swiss Chems product catalog scraper.

Scrapes https://swisschems.is/product-category/peptides/ — WooCommerce
storefront with the Storefront theme. Returns list[Product]. Does NOT
include affiliate ref codes; ref injection happens at render time in the
Astro template via `productAffiliateUrl`.
"""

from __future__ import annotations

import requests

from ._models import Product
from ._woocommerce import parse_woocommerce_listing

SCRAPER_VERSION = "swiss_chems.v1"
CATEGORY_URL = "https://swisschems.is/product-category/peptides/"
BASE_URL = "https://swisschems.is"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def _fetch_listing() -> str:
    """Return HTML of the peptides category page. Patched in tests."""
    resp = requests.get(
        CATEGORY_URL,
        headers={"User-Agent": USER_AGENT},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.text


def scrape() -> list[Product]:
    html = _fetch_listing()
    raw = parse_woocommerce_listing(html, base_url=BASE_URL)
    return [Product(**row) for row in raw]
