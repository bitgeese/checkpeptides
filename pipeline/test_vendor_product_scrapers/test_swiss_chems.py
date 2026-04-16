"""Tests for the swiss-chems scraper."""

from pathlib import Path
from unittest.mock import patch

from vendor_product_scrapers import Product
from vendor_product_scrapers import swiss_chems

FIXTURE = Path(__file__).parent / "fixtures" / "swiss_chems.html"


def test_scrape_returns_products_from_fixture():
    html = FIXTURE.read_text()

    with patch.object(swiss_chems, "_fetch_listing", return_value=html):
        products = swiss_chems.scrape()

    assert len(products) >= 5, f"expected at least 5 products, got {len(products)}"
    assert all(isinstance(p, Product) for p in products)
    assert all(p.url.startswith("https://swisschems.is/") for p in products)
    assert all(p.slug for p in products)


def test_majority_have_price():
    html = FIXTURE.read_text()

    with patch.object(swiss_chems, "_fetch_listing", return_value=html):
        products = swiss_chems.scrape()

    priced = [p for p in products if p.price_usd is not None]
    assert len(priced) / max(len(products), 1) > 0.5
