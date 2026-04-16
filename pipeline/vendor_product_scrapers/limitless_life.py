"""Limitless Life Nootropics product catalog scraper.

Runs on BigCommerce (Stencil theme) as Limitless Biotech. The /shop/ page is
JS-rendered with no SSR products; the /shop-a-z/ page renders 12 cards
server-side, which is enough for the partner-page featured grid.
"""

from __future__ import annotations

import requests

from ._models import Product
from ._bigcommerce import parse_bigcommerce_listing

SCRAPER_VERSION = "limitless_life.v1"
CATEGORY_URL = "https://limitlesslifenootropics.com/shop-a-z/"
BASE_URL = "https://limitlesslifenootropics.com"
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
    raw = parse_bigcommerce_listing(html, base_url=BASE_URL)
    return [Product(**row) for row in raw]
