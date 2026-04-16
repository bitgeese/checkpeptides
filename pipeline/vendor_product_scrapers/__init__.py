"""Per-vendor product scrapers for tier-1 affiliate partners.

Each scraper module exposes a single pure function `scrape() -> list[Product]`.
Run via Modal function `scrape_vendor_products` (see modal_enrich.py) or
directly via `python -m pipeline.vendor_product_scrapers.<slug>`.
"""

from ._models import Product

__all__ = ["Product"]
