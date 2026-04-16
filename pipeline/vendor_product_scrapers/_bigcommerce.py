"""Shared parser for BigCommerce (Stencil theme) product-listing pages.

BigCommerce storefronts expose `<article class="card" data-entity-id=...>`
cards with data-attributes that hold the product name, price, and link.
Used by limitless-life (which rebranded to Limitless Biotech / BigCommerce).
"""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


PRICE_RE = re.compile(r"[\d,]+\.?\d*")


def _extract_price(text: str) -> float | None:
    if not text:
        return None
    cleaned = text.replace(",", "")
    matches = PRICE_RE.findall(cleaned)
    if not matches:
        return None
    try:
        nums = [float(m) for m in matches if m and m != "."]
    except ValueError:
        return None
    return min(nums) if nums else None


def _slug_from_url(url: str) -> str:
    path = urlparse(url).path.rstrip("/")
    return path.rsplit("/", 1)[-1]


def parse_bigcommerce_listing(html: str, *, base_url: str) -> list[dict]:
    """Parse a BigCommerce Stencil product-list page.

    Returns {slug, name, url, price_usd, dose_mg, in_stock, raw_category} dicts.
    in_stock is True unless the card explicitly renders a 'Sold Out' state —
    BigCommerce doesn't always mark OOS on listings, so assume in-stock by default
    and let the detail page or cart API correct it if needed.
    """
    soup = BeautifulSoup(html, "html.parser")
    products: list[dict] = []
    seen_slugs: set[str] = set()

    for card in soup.select("article.card[data-entity-id]"):
        name = (card.get("data-name") or "").strip()
        if not name:
            continue

        link = card.select_one("a.card-figure__link[href]") or card.find("a", href=True)
        if link is None or not link.get("href"):
            continue
        url = urljoin(base_url, link["href"])
        slug = _slug_from_url(url)
        if not slug or slug in seen_slugs:
            continue

        price_attr = card.get("data-product-price") or ""
        price_usd = _extract_price(price_attr)
        if price_usd is None:
            # Some cards use a range label only; fall back to the .price element
            price_el = card.select_one(".price")
            if price_el:
                price_usd = _extract_price(price_el.get_text(" ", strip=True))

        sold_out = bool(card.select_one(".sold-out, .card-figcaption-body--sold-out"))

        # BigCommerce exposes a multi-category string in data-product-category;
        # take the first segment as a hint for grouping.
        raw_category = None
        cat_attr = card.get("data-product-category") or ""
        if cat_attr:
            first = cat_attr.strip().split(",")[0].strip()
            raw_category = first or None

        products.append({
            "slug": slug,
            "name": name,
            "url": url,
            "price_usd": price_usd,
            "dose_mg": None,
            "in_stock": not sold_out,
            "raw_category": raw_category,
        })
        seen_slugs.add(slug)

    return products
