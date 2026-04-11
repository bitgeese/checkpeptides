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
