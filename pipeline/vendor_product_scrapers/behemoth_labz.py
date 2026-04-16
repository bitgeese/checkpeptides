"""Behemoth Labz product catalog scraper.

WooCommerce storefront at behemothlabz.com. Peptides category holds 20+
products on page 1 — no pagination needed for the first MVP pass.
"""

from __future__ import annotations

import requests

from ._models import Product
from ._woocommerce import parse_woocommerce_listing

SCRAPER_VERSION = "behemoth_labz.v1"
CATEGORY_URL = "https://behemothlabz.com/product-category/peptides/"
BASE_URL = "https://behemothlabz.com"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def _fetch_listing() -> str:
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
