"""Shared Product model returned by every vendor scraper."""

from __future__ import annotations

from pydantic import BaseModel


class Product(BaseModel):
    """One scraped product listing from a vendor storefront.

    Fields must be populated by every scraper; optional fields may be None
    when the storefront doesn't expose them on the listing page.
    """

    slug: str
    name: str
    url: str
    price_usd: float | None
    dose_mg: float | None
    in_stock: bool
    raw_category: str | None = None

    model_config = {"str_strip_whitespace": True}
