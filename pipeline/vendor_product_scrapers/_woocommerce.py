"""Shared parser for WooCommerce storefront listing pages.

All 4 tier-1 partners (swiss-chems, behemoth-labz, limitless-life,
sports-tech-labs) run WooCommerce. This module holds the generic parser;
per-vendor modules handle site-specific pagination, URL construction, and
selector overrides if needed.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


PRICE_RE = re.compile(r"[\d,]+\.?\d*")


def _extract_price(el) -> float | None:
    """Pull a USD float out of a .price element. Returns the lowest number
    found (WooCommerce renders sale prices as 'was $89.95 now $69.95' — we
    want $69.95 as the current ask)."""
    if el is None:
        return None
    text = el.get_text(" ", strip=True).replace(",", "")
    matches = PRICE_RE.findall(text)
    if not matches:
        return None
    try:
        nums = [float(m) for m in matches if m and m != "."]
    except ValueError:
        return None
    return min(nums) if nums else None


def _slug_from_url(url: str) -> str:
    """Derive a stable product slug from a WooCommerce product URL.

    Example: https://swisschems.is/product/bpc-157/ → 'bpc-157'
    """
    path = urlparse(url).path.rstrip("/")
    return path.rsplit("/", 1)[-1]


def parse_woocommerce_listing(html: str, *, base_url: str) -> list[dict]:
    """Parse a WooCommerce category/shop listing page.

    Returns a list of {slug, name, url, price_usd, dose_mg, in_stock, raw_category}
    dicts. dose_mg is left as None at this layer (too site-specific); per-vendor
    modules can enrich the dict after calling this helper if needed.
    """
    soup = BeautifulSoup(html, "html.parser")
    products: list[dict] = []
    seen_slugs: set[str] = set()

    for li in soup.select("li.product, div.product"):
        classes = li.get("class", [])
        if "type-product" not in classes:
            continue

        link = li.select_one(
            "a.woocommerce-LoopProduct-link, a.woocommerce-loop-product__link"
        ) or li.find("a", href=True)
        if link is None or not link.get("href"):
            continue

        url = urljoin(base_url, link["href"])
        slug = _slug_from_url(url)
        if not slug or slug in seen_slugs:
            continue

        title_el = li.select_one(".woocommerce-loop-product__title, h2, h3")
        if title_el:
            name = title_el.get_text(strip=True)
        else:
            img = li.select_one("img[alt]")
            name = img.get("alt", "").strip() if img else ""
        if not name:
            continue

        price_usd = _extract_price(li.select_one(".price"))

        in_stock = "outofstock" not in classes

        products.append({
            "slug": slug,
            "name": name,
            "url": url,
            "price_usd": price_usd,
            "dose_mg": None,
            "in_stock": in_stock,
            "raw_category": None,
        })
        seen_slugs.add(slug)

    return products
