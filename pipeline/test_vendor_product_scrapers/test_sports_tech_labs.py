"""Tests for the sports-tech-labs scraper."""

from pathlib import Path
from unittest.mock import patch

from vendor_product_scrapers import Product
from vendor_product_scrapers import sports_tech_labs

FIXTURE = Path(__file__).parent / "fixtures" / "sports_tech_labs.html"


def test_scrape_returns_products_from_fixture():
    html = FIXTURE.read_text()

    with patch.object(sports_tech_labs, "_fetch_listing", return_value=html):
        products = sports_tech_labs.scrape()

    assert len(products) >= 10
    assert all(isinstance(p, Product) for p in products)
    assert all(p.url.startswith("https://sportstechnologylabs.com/") for p in products)


def test_majority_have_price():
    html = FIXTURE.read_text()

    with patch.object(sports_tech_labs, "_fetch_listing", return_value=html):
        products = sports_tech_labs.scrape()

    priced = [p for p in products if p.price_usd is not None]
    assert len(priced) / max(len(products), 1) > 0.5
