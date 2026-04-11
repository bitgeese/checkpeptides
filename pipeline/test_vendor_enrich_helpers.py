from vendor_enrich_helpers import detect_operational_status


def test_live_normal_homepage():
    html = "<html><body><h1>Welcome to Swiss Chems</h1><p>Buy peptides here.</p></body></html>" + ("x" * 500)
    final_url = "https://swisschems.is/"
    original_url = "https://swisschems.is/"
    status, reason = detect_operational_status(html, final_url, original_url, http_status=200)
    assert status == "live"
    assert reason is None


def test_shut_down_discontinued_message():
    html = "<html><body>Our company has voluntarily discontinued all product sales as of March 2026.</body></html>" + ("x" * 500)
    status, reason = detect_operational_status(html, "https://peptidesciences.com/", "https://www.peptidesciences.com/", 200)
    assert status == "shut_down"
    assert "discontinued" in reason.lower()


def test_for_sale_godaddy_parking():
    html = "<html><body>This domain is for sale. Buy this domain on GoDaddy.</body></html>" + ("x" * 500)
    final_url = "https://forsale.godaddy.com/forsale/americanpeptide.com"
    status, reason = detect_operational_status(html, final_url, "https://americanpeptide.com/", 200)
    assert status == "for_sale"
    assert "godaddy" in reason.lower() or "for sale" in reason.lower()


def test_rebranded_different_domain():
    html = "<html><body>Coming Soon - Soma Chems</body></html>" + ("x" * 500)
    final_url = "https://peptidecoupons.com/"
    original_url = "https://aminoasylum.shop/"
    status, reason = detect_operational_status(html, final_url, original_url, 200)
    assert status == "rebranded"


def test_login_gated_401():
    status, reason = detect_operational_status("<html>Please log in</html>", "https://lotilabs.com/login", "https://lotilabs.com/", 401)
    assert status == "login_gated"


def test_tiny_body_treated_as_unknown():
    status, reason = detect_operational_status("x", "https://example.com/", "https://example.com/", 200)
    assert status == "unknown"


def test_server_error_unknown():
    status, reason = detect_operational_status("", "https://example.com/", "https://example.com/", 503)
    assert status == "unknown"


from vendor_enrich_helpers import (
    extract_coa_info,
    extract_shipping_countries,
    extract_price_range,
    extract_lab_partner,
)


def test_extract_coa_from_dedicated_page_link():
    html = """
    <html><body>
      <a href="/certificate-of-analysis/">Certificate of Analysis</a>
      <a href="/lab-results/bpc157-batch-42.pdf">BPC-157 Lab Result PDF</a>
      <a href="/coa-tb500.pdf">TB-500 COA PDF</a>
    </body></html>
    """
    result = extract_coa_info(html, "https://example.com/")
    assert result["coa_url"] == "https://example.com/certificate-of-analysis/"
    assert result["coa_pdf_count"] == 2


def test_extract_coa_no_links_returns_none():
    html = "<html><body><p>Nothing here.</p></body></html>"
    result = extract_coa_info(html, "https://example.com/")
    assert result["coa_url"] is None
    assert result["coa_pdf_count"] == 0


def test_extract_coa_rejects_root_url_false_positive():
    """An anchor with root href that contains 'lab' in text must not
    resolve to the domain root and be stored as the COA URL."""
    html = '<html><body><a href="/">We test in a lab</a></body></html>'
    result = extract_coa_info(html, "https://swisschems.is/")
    assert result["coa_url"] is None


def test_extract_shipping_countries_basic():
    html = "We ship to the United States, UK, Canada, and the European Union."
    countries = extract_shipping_countries(html)
    assert "US" in countries
    assert "UK" in countries
    assert "Canada" in countries
    assert "EU" in countries


def test_extract_shipping_countries_dedupes():
    html = "Ships to US. United States customers. us orders ship fast."
    countries = extract_shipping_countries(html)
    assert countries.count("US") == 1


def test_extract_price_range_from_product_cards():
    html = """
    <html><body>
      <div class="product-card"><span>BPC-157</span><span>$42.50</span></div>
      <div class="product-card"><span>TB-500</span><span>$89.99</span></div>
      <div class="product-card"><span>Sermorelin</span><span>$125.00</span></div>
      <div class="product-card"><span>Semaglutide</span><span>$280.00</span></div>
    </body></html>
    """
    result = extract_price_range(html)
    assert result["min"] == 42.50
    assert result["max"] == 280.00


def test_extract_price_range_discards_outliers():
    html = """
    <html><body>
      <div class="product"><span>$0.50</span></div>
      <div class="product"><span>$45.00</span></div>
      <div class="product"><span>$80.00</span></div>
      <div class="product"><span>$10000.00</span></div>
    </body></html>
    """
    result = extract_price_range(html)
    assert result["min"] == 45.00
    assert result["max"] == 80.00


def test_extract_price_range_fewer_than_3_returns_none():
    html = '<div class="product"><span>$42.00</span></div>'
    result = extract_price_range(html)
    assert result["min"] is None
    assert result["max"] is None


def test_extract_lab_partner_known_name():
    html = "<p>All products are third-party tested by Janoshik Analytical.</p>"
    assert extract_lab_partner(html) == "Janoshik"


def test_extract_lab_partner_no_match():
    html = "<p>We test our products in-house.</p>"
    assert extract_lab_partner(html) is None
