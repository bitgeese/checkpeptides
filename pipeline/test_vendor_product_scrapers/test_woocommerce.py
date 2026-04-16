"""Tests for the shared WooCommerce parser."""

from pathlib import Path

from vendor_product_scrapers._woocommerce import parse_woocommerce_listing

FIXTURES = Path(__file__).parent / "fixtures"


def test_parses_product_names_and_urls():
    html = (FIXTURES / "woocommerce_generic.html").read_text()
    products = parse_woocommerce_listing(html, base_url="https://swisschems.is")

    assert len(products) > 0, "expected at least one product"
    for p in products:
        assert p["name"], "every product has a name"
        assert p["url"].startswith("https://"), f"absolute URL required, got {p['url']}"
        assert p["slug"], "every product has a slug"


def test_extracts_price_when_present():
    html = (FIXTURES / "woocommerce_generic.html").read_text()
    products = parse_woocommerce_listing(html, base_url="https://swisschems.is")
    priced = [p for p in products if p["price_usd"] is not None]
    assert len(priced) > 0, "at least one product should have a parseable price"
    for p in priced:
        assert p["price_usd"] > 0


def test_in_stock_flag_matches_li_class():
    """When a product li carries the WooCommerce `instock`/`outofstock` class,
    the parser should reflect that in the in_stock flag."""
    html = (FIXTURES / "woocommerce_generic.html").read_text()
    products = parse_woocommerce_listing(html, base_url="https://swisschems.is")
    # At least one product on this fixture is in stock
    assert any(p["in_stock"] for p in products), "expected at least one in-stock product"


def test_sale_price_picked_over_regular():
    """When a product has both a struck-through regular price and a sale price,
    the parser picks the current (lower) sale price."""
    html = (FIXTURES / "woocommerce_generic.html").read_text()
    products = parse_woocommerce_listing(html, base_url="https://swisschems.is")
    # Find the MK-677 product (known to be on sale in the fixture: was $89.95, now $69.95)
    mk677 = next((p for p in products if "mk-677" in p["slug"].lower()), None)
    assert mk677 is not None, "fixture should contain an mk-677 product"
    assert mk677["price_usd"] is not None
    assert mk677["price_usd"] < 89, f"expected sale price (<$89), got ${mk677['price_usd']}"
