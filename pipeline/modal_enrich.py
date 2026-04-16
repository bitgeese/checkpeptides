"""Modal app for CheckPeptides vendor enrichment.

Functions:
    enrich_vendor        - Per-vendor liveness + COA/shipping/pricing/lab enrichment (parallel)
    load_affiliate_config - Load vendors-affiliate.yml into the vendors table
    weekly_monitor       - Weekly Plausible pull + Telegram summary (scheduled Mon 8am UTC)
    monthly_vendor_refresh - Monthly re-enrich + diff + Telegram digest (scheduled 1st 6am UTC)

Entrypoints:
    enrich_all           - modal run modal_enrich.py::enrich_all
    enrich_single --slug - modal run modal_enrich.py::enrich_single --slug swiss-chems

Deploy:
    modal deploy modal_enrich.py
"""

from __future__ import annotations

import os
import sys
import modal

app = modal.App("checkpeptides-enrich")

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "psycopg2-binary>=2.9",
        "requests>=2.31",
        "beautifulsoup4>=4.12",
        "pyyaml>=6.0",
        "pydantic>=2.0",
    )
    .add_local_file(
        local_path="vendor_enrich_helpers.py",
        remote_path="/root/vendor_enrich_helpers.py",
    )
    .add_local_file(
        local_path="vendors-affiliate.yml",
        remote_path="/root/vendors-affiliate.yml",
    )
    .add_local_dir(
        local_path="vendor_product_scrapers",
        remote_path="/root/vendor_product_scrapers",
    )
)

SECRETS = [
    modal.Secret.from_name("supabase-cp"),
    modal.Secret.from_name("telegram-checkpeptides"),
]


def _get_conn():
    import psycopg2
    return psycopg2.connect(os.environ["SUPABASE_URL"])


def _log_change(cur, vendor_id: int, field: str, old_value, new_value, detected_by: str) -> None:
    if str(old_value) == str(new_value):
        return
    cur.execute(
        """INSERT INTO vendor_research_log (vendor_id, field_changed, old_value, new_value, detected_by)
           VALUES (%s, %s, %s, %s, %s)""",
        (vendor_id, field, str(old_value) if old_value is not None else None,
         str(new_value) if new_value is not None else None, detected_by),
    )


# ─── load_affiliate_config ───────────────────────────────────────────────────

@app.function(image=image, secrets=SECRETS, timeout=60)
def load_affiliate_config() -> dict:
    """Load pipeline/vendors-affiliate.yml into the vendors table.

    Returns a summary dict: {'updated': int, 'warnings': [str]}.
    """
    import yaml

    with open("/root/vendors-affiliate.yml") as f:
        config = yaml.safe_load(f)

    allowed_fields = (
        "affiliate_tier", "program_type", "affiliate_url", "commission_rate",
        "commission_notes", "signup_url", "operational_status",
        "shut_down_reason", "shut_down_verified_at",
        # Partner-mode merchandising (added 2026-04-16)
        "deal_copy", "product_ref_param",
        "trustpilot_rating", "trustpilot_count", "trustpilot_quote",
        "bbb_rating", "bbb_accreditation",
    )

    warnings: list[str] = []
    updated = 0

    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            for slug, entry in config.items():
                cur.execute("SELECT id FROM vendors WHERE slug = %s", (slug,))
                row = cur.fetchone()
                if not row:
                    warnings.append(f"vendor slug not found in DB: {slug}")
                    continue
                vendor_id = row[0]

                if entry.get("affiliate_tier") == 1:
                    url = entry.get("affiliate_url", "")
                    if "REPLACE_ME" in url:
                        warnings.append(
                            f"{slug}: tier 1 but ref code is REPLACE_ME — tier-2 CTA will render"
                        )

                set_clauses = []
                values = []
                for field, value in entry.items():
                    if field not in allowed_fields:
                        continue
                    set_clauses.append(f"{field} = %s")
                    values.append(value)

                if not set_clauses:
                    continue

                fields_to_track = [f for f in allowed_fields if f in entry]
                cur.execute(
                    f"SELECT {', '.join(fields_to_track)} FROM vendors WHERE id = %s",
                    (vendor_id,),
                )
                old_row = cur.fetchone() or (None,) * len(fields_to_track)
                old_values = dict(zip(fields_to_track, old_row))

                values.append(vendor_id)
                cur.execute(
                    f"UPDATE vendors SET {', '.join(set_clauses)} WHERE id = %s",
                    values,
                )

                for field, new_value in entry.items():
                    if field not in allowed_fields:
                        continue
                    _log_change(cur, vendor_id, field, old_values.get(field), new_value, "load_affiliate_config")

                updated += 1

            conn.commit()
    finally:
        conn.close()

    print(f"Loaded {updated} vendor entries")
    for warning in warnings:
        print(f"WARN: {warning}")
    return {"updated": updated, "warnings": warnings}


# ─── enrich_vendor ───────────────────────────────────────────────────────────

ENRICH_PATHS = {
    "coa": ["/coa", "/certificate-of-analysis", "/lab-results", "/third-party-testing", "/quality", "/testing"],
    # shipping-specific paths first; /faq only as a last-ditch fallback for country extraction
    "shipping": ["/shipping", "/shipping-policy", "/shipping-information", "/delivery", "/faq"],
    "products": ["/shop", "/products", "/store", "/peptides"],
    "about": ["/about"],
}

CRAWL_TIMEOUT_SECONDS = 20
CRAWL_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
}


def _fetch(url: str) -> tuple[str, int, str]:
    """Fetch a URL with redirects. Returns (html, status, final_url)."""
    import requests
    try:
        r = requests.get(url, headers=CRAWL_HEADERS, timeout=CRAWL_TIMEOUT_SECONDS, allow_redirects=True)
        return r.text, r.status_code, r.url
    except requests.RequestException:
        return "", 0, url


def _fetch_first_200(base_url: str, paths: list[str]) -> tuple[str | None, str]:
    """Try paths in order, return (url, html) of first 2xx response. (None, '') on total failure."""
    for path in paths:
        url = base_url.rstrip("/") + path
        html, status, final_url = _fetch(url)
        if 200 <= status < 300 and html:
            return final_url, html
    return None, ""


@app.function(image=image, secrets=SECRETS, timeout=300, retries=2, max_containers=15)
def enrich_vendor(slug: str) -> dict:
    """Enrich a single vendor. Returns a summary dict."""
    sys.path.insert(0, "/root")
    from vendor_enrich_helpers import (
        detect_operational_status,
        extract_coa_info,
        extract_shipping_countries,
        extract_price_range,
        extract_lab_partner,
    )

    conn = _get_conn()
    result: dict = {"slug": slug, "changes": {}, "error": None}

    try:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT id, website, operational_status, coa_url, coa_pdf_count,
                          shipping_countries, shipping_policy_url,
                          price_range_min_usd, price_range_max_usd, lab_partner,
                          shut_down_verified_at
                     FROM vendors WHERE slug = %s""",
                (slug,),
            )
            row = cur.fetchone()
            if not row:
                result["error"] = "vendor not found"
                return result

            (vendor_id, website, old_status, old_coa_url, old_coa_count,
             old_ship_countries, old_ship_url, old_price_min, old_price_max, old_lab,
             curator_verified_at) = row

            if not website:
                result["error"] = "no website on record"
                return result

            # If a curator has hand-verified this vendor's state (via vendors-affiliate.yml),
            # respect it: skip enrichment entirely. The monthly refresh relies on the curator
            # re-verifying after changes are flagged in vendor_research_log.
            if curator_verified_at is not None:
                result["changes"]["skipped"] = f"curator-verified at {curator_verified_at}"
                return result

            home_html, http_status, final_url = _fetch(website)
            new_status, reason = detect_operational_status(home_html, final_url, website, http_status)

            _log_change(cur, vendor_id, "operational_status", old_status, new_status, "enrich_vendor")

            if new_status != "live":
                cur.execute(
                    """UPDATE vendors SET operational_status = %s, shut_down_reason = COALESCE(%s, shut_down_reason),
                                          last_enriched_at = NOW() WHERE id = %s""",
                    (new_status, reason, vendor_id),
                )
                conn.commit()
                result["changes"]["operational_status"] = new_status
                return result

            from urllib.parse import urlparse as _urlparse

            coa_info = extract_coa_info(home_html, final_url)
            coa_page_url, coa_html = _fetch_first_200(website, ENRICH_PATHS["coa"])
            # Reject fallback URLs that redirected to the domain root — those are
            # not real COA pages, they're silent redirects on 404.
            if coa_page_url:
                fb_path = _urlparse(coa_page_url).path
                if not fb_path or fb_path in ("/", ""):
                    coa_page_url = None
            if coa_page_url and not coa_info["coa_url"]:
                coa_info["coa_url"] = coa_page_url
                page_extract = extract_coa_info(coa_html, coa_page_url)
                coa_info["coa_pdf_count"] = max(coa_info["coa_pdf_count"], page_extract["coa_pdf_count"])

            shipping_url, shipping_html = _fetch_first_200(website, ENRICH_PATHS["shipping"])
            countries = extract_shipping_countries(shipping_html or home_html)

            _, products_html = _fetch_first_200(website, ENRICH_PATHS["products"])
            price_range = extract_price_range(products_html or home_html)

            _, about_html = _fetch_first_200(website, ENRICH_PATHS["about"])
            lab = extract_lab_partner((about_html or "") + home_html)

            updates = {
                "operational_status": "live",
                "coa_url": coa_info["coa_url"],
                "coa_pdf_count": coa_info["coa_pdf_count"],
                "shipping_countries": countries if countries else None,
                "shipping_policy_url": shipping_url,
                "price_range_min_usd": price_range["min"],
                "price_range_max_usd": price_range["max"],
                "lab_partner": lab,
            }

            _log_change(cur, vendor_id, "coa_url", old_coa_url, updates["coa_url"], "enrich_vendor")
            _log_change(cur, vendor_id, "coa_pdf_count", old_coa_count, updates["coa_pdf_count"], "enrich_vendor")
            _log_change(cur, vendor_id, "shipping_countries", old_ship_countries, updates["shipping_countries"], "enrich_vendor")
            _log_change(cur, vendor_id, "shipping_policy_url", old_ship_url, updates["shipping_policy_url"], "enrich_vendor")
            _log_change(cur, vendor_id, "price_range_min_usd", old_price_min, updates["price_range_min_usd"], "enrich_vendor")
            _log_change(cur, vendor_id, "price_range_max_usd", old_price_max, updates["price_range_max_usd"], "enrich_vendor")
            _log_change(cur, vendor_id, "lab_partner", old_lab, updates["lab_partner"], "enrich_vendor")

            cur.execute(
                """UPDATE vendors SET
                       operational_status = %s,
                       coa_url = %s,
                       coa_pdf_count = %s,
                       shipping_countries = %s,
                       shipping_policy_url = %s,
                       price_range_min_usd = %s,
                       price_range_max_usd = %s,
                       lab_partner = %s,
                       last_enriched_at = NOW()
                   WHERE id = %s""",
                (updates["operational_status"], updates["coa_url"], updates["coa_pdf_count"],
                 updates["shipping_countries"], updates["shipping_policy_url"],
                 updates["price_range_min_usd"], updates["price_range_max_usd"],
                 updates["lab_partner"], vendor_id),
            )
            conn.commit()
            result["changes"] = updates
    except Exception as e:
        result["error"] = str(e)
    finally:
        conn.close()

    return result


# ─── Entrypoints ─────────────────────────────────────────────────────────────

@app.local_entrypoint()
def enrich_all():
    """Fetch all vendor slugs and enrich them in parallel."""
    import psycopg2
    conn = psycopg2.connect(os.environ["SUPABASE_URL"])
    with conn.cursor() as cur:
        cur.execute("SELECT slug FROM vendors ORDER BY trust_score DESC NULLS LAST")
        slugs = [r[0] for r in cur.fetchall()]
    conn.close()

    print(f"Enriching {len(slugs)} vendors...")
    results = list(enrich_vendor.map(slugs))
    ok = sum(1 for r in results if not r["error"])
    failed = [r["slug"] for r in results if r["error"]]
    print(f"Done. {ok}/{len(results)} succeeded.")
    if failed:
        print(f"Failed: {failed}")
        for r in results:
            if r["error"]:
                print(f"  {r['slug']}: {r['error']}")


@app.local_entrypoint()
def enrich_single(slug: str):
    """Enrich one vendor by slug."""
    result = enrich_vendor.remote(slug)
    print(result)


# ─── weekly_monitor ──────────────────────────────────────────────────────────

def _send_telegram(message: str) -> None:
    """Post a message to @checkpeptides_monitor_bot via Telegram Bot API."""
    import requests
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print(f"[telegram skipped — no secret] {message[:200]}")
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": message, "parse_mode": "Markdown", "disable_web_page_preview": True},
            timeout=10,
        )
    except requests.RequestException as e:
        print(f"[telegram failed] {e}")


def _plausible_events(site_id: str, event_name: str, period: str = "7d") -> list[dict]:
    """Pull custom event breakdown (grouped by program prop) from Plausible v2 API.

    Normalizes the v2 response into a list of {'program': str, 'events': int} dicts.
    """
    import requests
    api_key = os.environ.get("PLAUSIBLE_API_KEY")
    if not api_key:
        return []
    try:
        r = requests.post(
            "https://plausible.io/api/v2/query",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "site_id": site_id,
                "metrics": ["events"],
                "date_range": period,
                "dimensions": ["event:props:program"],
                "filters": [["is", "event:name", [event_name]]],
                "order_by": [["events", "desc"]],
            },
            timeout=15,
        )
        if r.status_code == 200:
            raw = r.json().get("results", [])
            return [
                {
                    "program": (row.get("dimensions") or ["(none)"])[0],
                    "events": (row.get("metrics") or [0])[0],
                }
                for row in raw
            ]
    except requests.RequestException:
        pass
    return []


def _plausible_totals(site_id: str, period: str = "7d") -> dict:
    """Return {'visitors': int, 'pageviews': int} for the site over the period."""
    import requests
    api_key = os.environ.get("PLAUSIBLE_API_KEY")
    if not api_key:
        return {"visitors": 0, "pageviews": 0}
    try:
        r = requests.post(
            "https://plausible.io/api/v2/query",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "site_id": site_id,
                "metrics": ["visitors", "pageviews"],
                "date_range": period,
            },
            timeout=15,
        )
        if r.status_code == 200 and r.json().get("results"):
            m = r.json()["results"][0]["metrics"]
            return {"visitors": m[0], "pageviews": m[1]}
    except requests.RequestException:
        pass
    return {"visitors": 0, "pageviews": 0}


# ─── scrape_vendor_products ─────────────────────────────────────────────────

TIER1_SLUGS = (
    "swiss-chems",
    "behemoth-labz",
    "limitless-life-nootropics",
    "sports-technology-labs",
)

_SCRAPER_MODULE_BY_SLUG = {
    "swiss-chems": "swiss_chems",
    "behemoth-labz": "behemoth_labz",
    "limitless-life-nootropics": "limitless_life",
    "sports-technology-labs": "sports_tech_labs",
}


@app.function(image=image, secrets=SECRETS, timeout=300, retries=1)
def scrape_vendor_products(slug: str) -> dict:
    """Scrape one partner's product catalog and upsert into vendor_products.

    Returns {'slug': str, 'scraped': int, 'in_stock': int, 'error': str|None}.
    Never raises — errors are returned in the dict so .starmap across all 4
    slugs never short-circuits on a single failure.
    """
    import importlib
    import sys
    import psycopg2

    if "/root" not in sys.path:
        sys.path.insert(0, "/root")

    module_name = _SCRAPER_MODULE_BY_SLUG.get(slug)
    if module_name is None:
        return {"slug": slug, "scraped": 0, "in_stock": 0, "error": f"no scraper for {slug}"}

    try:
        mod = importlib.import_module(f"vendor_product_scrapers.{module_name}")
        products = mod.scrape()
        scraper_version = mod.SCRAPER_VERSION
    except Exception as e:
        return {"slug": slug, "scraped": 0, "in_stock": 0, "error": f"{type(e).__name__}: {e}"}

    if not products:
        return {"slug": slug, "scraped": 0, "in_stock": 0, "error": "0 products returned"}

    conn = psycopg2.connect(os.environ["SUPABASE_URL"])
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM vendors WHERE slug = %s", (slug,))
            row = cur.fetchone()
            if row is None:
                return {"slug": slug, "scraped": 0, "in_stock": 0, "error": f"vendor {slug} not found in DB"}
            vendor_id = row[0]

            scraped_slugs = [p.slug for p in products]
            in_stock_count = 0

            for p in products:
                if p.in_stock:
                    in_stock_count += 1
                cur.execute(
                    """INSERT INTO vendor_products
                         (vendor_id, slug, name, url, price_usd, dose_mg, in_stock, raw_category, last_seen_at, scraper_version)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW(), %s)
                       ON CONFLICT (vendor_id, slug) DO UPDATE SET
                         name = EXCLUDED.name,
                         url = EXCLUDED.url,
                         price_usd = EXCLUDED.price_usd,
                         dose_mg = EXCLUDED.dose_mg,
                         in_stock = EXCLUDED.in_stock,
                         raw_category = EXCLUDED.raw_category,
                         last_seen_at = NOW(),
                         scraper_version = EXCLUDED.scraper_version""",
                    (vendor_id, p.slug, p.name, p.url, p.price_usd, p.dose_mg,
                     p.in_stock, p.raw_category, scraper_version),
                )

            if scraped_slugs:
                cur.execute(
                    """UPDATE vendor_products
                          SET in_stock = FALSE
                        WHERE vendor_id = %s
                          AND slug <> ALL(%s)
                          AND in_stock = TRUE""",
                    (vendor_id, scraped_slugs),
                )

        conn.commit()
    finally:
        conn.close()

    return {"slug": slug, "scraped": len(products), "in_stock": in_stock_count, "error": None}


@app.function(
    image=image,
    secrets=SECRETS + [modal.Secret.from_name("plausible-monitor")],
    timeout=600,
    schedule=modal.Cron("0 8 * * 1"),
)
def weekly_monitor():
    """Scrape partner product catalogs + pull Plausible events; post weekly summary to Telegram."""
    site_id = "checkpeptides.com"

    # 1. Scrape all 4 partner catalogs in parallel
    scrape_results = list(scrape_vendor_products.map(TIER1_SLUGS))

    # 2. Plausible pulls
    totals = _plausible_totals(site_id, "7d")
    affiliate_events = _plausible_events(site_id, "Outbound: Vendor Affiliate", "7d")
    direct_events = _plausible_events(site_id, "Outbound: Vendor Direct", "7d")
    hero_events = _plausible_events(site_id, "Outbound: Vendor Hero CTA", "7d")
    product_events = _plausible_events(site_id, "Outbound: Vendor Product", "7d")

    lines = [
        "📊 *CheckPeptides — Weekly Report*",
        f"👥 Traffic: {totals['visitors']:,} visitors, {totals['pageviews']:,} pageviews",
        "",
        "*Partner catalogs (fresh scrape):*",
    ]
    for r in scrape_results:
        if r.get("error"):
            lines.append(f"• `{r['slug']}`: ❌ {r['error']}")
        else:
            lines.append(f"• `{r['slug']}`: {r['in_stock']}/{r['scraped']} in stock")
    lines.append("")

    if affiliate_events:
        lines.append("*Tier-1 affiliate clicks (7d):*")
        for row in sorted(affiliate_events, key=lambda r: -r.get("events", 0)):
            lines.append(f"• `{row.get('program', 'unknown')}`: {row.get('events', 0)}")
    else:
        lines.append("*Tier-1 affiliate clicks (7d):* none")

    hero_total = sum(r.get("events", 0) for r in hero_events) if hero_events else 0
    product_total = sum(r.get("events", 0) for r in product_events) if product_events else 0
    lines.append(f"  _split:_ hero {hero_total} · product cards {product_total}")
    lines.append("")

    if direct_events:
        total_direct = sum(r.get("events", 0) for r in direct_events)
        lines.append(f"*Tier-2 direct clicks (7d):* {total_direct} total")
        top3 = sorted(direct_events, key=lambda r: -r.get("events", 0))[:3]
        for row in top3:
            lines.append(f"  · {row.get('program', 'unknown')}: {row.get('events', 0)}")
    else:
        lines.append("*Tier-2 direct clicks (7d):* none")

    _send_telegram("\n".join(lines))
    return {
        "affiliate": len(affiliate_events),
        "direct": len(direct_events),
        "scraped": sum(r.get("scraped", 0) for r in scrape_results),
        "scrape_errors": sum(1 for r in scrape_results if r.get("error")),
    }


# ─── monthly_vendor_refresh ──────────────────────────────────────────────────

@app.function(
    image=image,
    secrets=SECRETS,
    timeout=600,
)
def monthly_vendor_refresh():
    """Re-enrich all vendors, then post a Telegram digest of changes detected this run."""
    import psycopg2

    conn = psycopg2.connect(os.environ["SUPABASE_URL"])
    with conn.cursor() as cur:
        cur.execute("SELECT slug FROM vendors ORDER BY slug")
        slugs = [r[0] for r in cur.fetchall()]

    print(f"Refreshing {len(slugs)} vendors...")
    list(enrich_vendor.map(slugs))

    with conn.cursor() as cur:
        cur.execute(
            """SELECT v.slug, v.name, l.field_changed, l.old_value, l.new_value
                 FROM vendor_research_log l
                 JOIN vendors v ON v.id = l.vendor_id
                WHERE l.run_at >= NOW() - INTERVAL '1 day'
                  AND l.detected_by = 'enrich_vendor'
                ORDER BY v.slug, l.field_changed"""
        )
        diff_rows = cur.fetchall()
    conn.close()

    went_down: list[str] = []
    other_changes: list[tuple] = []

    for slug, name, field, old, new in diff_rows:
        if field == "operational_status" and old == "live" and new != "live":
            went_down.append(f"⚠️ *{name}* flipped to `{new}` ({old} → {new})")
        else:
            other_changes.append((slug, name, field, old, new))

    lines = ["🔄 *Monthly vendor refresh*", f"Vendors processed: {len(slugs)}", ""]

    if went_down:
        lines.append("*Vendors went down:*")
        lines.extend(went_down)
        lines.append("")

    if other_changes:
        lines.append(f"*Other changes ({len(other_changes)}):*")
        for slug, name, field, old, new in other_changes[:30]:
            old_str = (str(old) or "∅")[:40]
            new_str = (str(new) or "∅")[:40]
            lines.append(f"• {name} / `{field}`: {old_str} → {new_str}")
        if len(other_changes) > 30:
            lines.append(f"_...and {len(other_changes) - 30} more_")
    elif not went_down:
        lines.append("_No changes detected._")

    _send_telegram("\n".join(lines))
    return {"processed": len(slugs), "changes": len(diff_rows), "went_down": len(went_down)}
