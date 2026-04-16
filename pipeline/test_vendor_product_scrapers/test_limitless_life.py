"""Tests for the limitless-life scraper (BigCommerce Stencil theme)."""

from pathlib import Path
from unittest.mock import patch

from vendor_product_scrapers import Product
from vendor_product_scrapers import limitless_life

FIXTURE = Path(__file__).parent / "fixtures" / "limitless_life.html"


def test_scrape_returns_products_from_fixture():
    html = FIXTURE.read_text()

    with patch.object(limitless_life, "_fetch_listing", return_value=html):
        products = limitless_life.scrape()

    assert len(products) >= 5
    assert all(isinstance(p, Product) for p in products)
    assert all(p.url.startswith("https://limitlesslifenootropics.com/") for p in products)


def test_products_have_names_and_slugs():
    html = FIXTURE.read_text()

    with patch.object(limitless_life, "_fetch_listing", return_value=html):
        products = limitless_life.scrape()

    for p in products:
        assert p.name, "every product should have a name"
        assert p.slug and "/" not in p.slug
