"""Sports Technology Labs product catalog scraper.

WooCommerce storefront at sportstechnologylabs.com. First /shop/ page returns
24 products — enough for the partner-page featured grid.

Note: affiliate ref code is still REPLACE_ME pending signup. The template
gates partner-mode rendering on a real ref code, so this scraper will run
but its products won't display on the public site until the ref lands.
"""

from __future__ import annotations

import requests

from ._models import Product
from ._woocommerce import parse_woocommerce_listing

SCRAPER_VERSION = "sports_tech_labs.v1"
CATEGORY_URL = "https://sportstechnologylabs.com/shop/"
BASE_URL = "https://sportstechnologylabs.com"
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
