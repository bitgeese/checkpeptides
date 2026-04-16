"""Tests for the behemoth-labz scraper."""

from pathlib import Path
from unittest.mock import patch

from vendor_product_scrapers import Product
from vendor_product_scrapers import behemoth_labz

FIXTURE = Path(__file__).parent / "fixtures" / "behemoth_labz.html"


def test_scrape_returns_products_from_fixture():
    html = FIXTURE.read_text()

    with patch.object(behemoth_labz, "_fetch_listing", return_value=html):
        products = behemoth_labz.scrape()

    assert len(products) >= 10
    assert all(isinstance(p, Product) for p in products)
    assert all(p.url.startswith("https://behemothlabz.com/") for p in products)


def test_every_product_has_clean_slug():
    html = FIXTURE.read_text()

    with patch.object(behemoth_labz, "_fetch_listing", return_value=html):
        products = behemoth_labz.scrape()

    for p in products:
        assert p.slug and "/" not in p.slug
