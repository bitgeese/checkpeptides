"""Fetch vendor reputation signals via DataForSEO SERP API."""
import base64
import json
import time
import re
import requests
from db import get_connection, get_cursor
from config import (
    DATAFORSEO_LOGIN,
    DATAFORSEO_PASSWORD,
    DATAFORSEO_SERP,
    VENDOR_SEEDS,
    slugify,
)


def get_auth_header() -> dict:
    token = base64.b64encode(
        f"{DATAFORSEO_LOGIN}:{DATAFORSEO_PASSWORD}".encode()
    ).decode()
    return {
        'Authorization': f'Basic {token}',
        'Content-Type': 'application/json',
    }


# ─── SEED ────────────────────────────────────────────────────────────────────

def seed_vendors(conn, cur) -> list:
    """Insert vendors from config seeds. Return list of DB vendor dicts."""
    inserted = []
    for v in VENDOR_SEEDS:
        slug = slugify(v['name'])
        payment_methods = v.get('payment_methods', [])
        cur.execute(
            """
            INSERT INTO vendors
                (name, slug, website, coa_available, hplc_testing,
                 third_party_lab, batch_tracking, years_in_business,
                 payment_methods, proper_disclaimers, no_health_claims)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (slug) DO UPDATE
                SET website = EXCLUDED.website,
                    coa_available = EXCLUDED.coa_available,
                    hplc_testing = EXCLUDED.hplc_testing,
                    third_party_lab = EXCLUDED.third_party_lab,
                    batch_tracking = EXCLUDED.batch_tracking,
                    years_in_business = EXCLUDED.years_in_business,
                    payment_methods = EXCLUDED.payment_methods,
                    proper_disclaimers = EXCLUDED.proper_disclaimers,
                    no_health_claims = EXCLUDED.no_health_claims
            RETURNING id, name, slug
            """,
            (
                v['name'], slug, v.get('website'),
                v.get('coa_available', False),
                v.get('hplc_testing', False),
                v.get('third_party_lab'),
                v.get('batch_tracking', False),
                v.get('years_in_business', 0),
                payment_methods,
                v.get('proper_disclaimers', False),
                v.get('no_health_claims', False),
            ),
        )
        row = cur.fetchone()
        inserted.append({'id': row['id'], 'name': row['name'], 'slug': row['slug']})
    conn.commit()
    print(f"  Seeded {len(inserted)} vendors.")
    return inserted


# ─── SERP FETCH ───────────────────────────────────────────────────────────────

def fetch_serp_for_vendor(vendor_name: str) -> list:
    """Search SERP for '{vendor_name} reviews', return organic items."""
    keyword = f"{vendor_name} reviews"
    payload = [
        {
            "keyword": keyword,
            "location_name": "United States",
            "language_code": "en",
            "device": "desktop",
            "depth": 20,
        }
    ]
    try:
        resp = requests.post(
            DATAFORSEO_SERP,
            headers=get_auth_header(),
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        tasks = data.get('tasks', [])
        if not tasks:
            return []
        result = tasks[0].get('result', [])
        if not result:
            return []
        items = result[0].get('items', [])
        return items or []
    except Exception as e:
        print(f"    ERROR fetching SERP for {vendor_name}: {e}")
        return []


# ─── PARSE SIGNALS ────────────────────────────────────────────────────────────

_TRUSTPILOT_RE = re.compile(r'(\d+(?:\.\d+)?)\s*/?\s*5', re.IGNORECASE)
_RATING_RE = re.compile(r'(\d+(?:\.\d+)?)\s*(?:out\s*of\s*5|stars?|/5)', re.IGNORECASE)


def parse_rating_from_snippet(snippet: str) -> float | None:
    if not snippet:
        return None
    m = _TRUSTPILOT_RE.search(snippet)
    if not m:
        m = _RATING_RE.search(snippet)
    if m:
        val = float(m.group(1))
        if 0 <= val <= 5:
            return val
    return None


def classify_item(item: dict) -> dict | None:
    """
    Returns a dict with keys: source, url, rating, has_complaints, is_fda_warning
    or None if not a recognised signal source.
    """
    url = (item.get('url') or '').lower()
    title = (item.get('title') or '').lower()
    snippet = item.get('description') or item.get('snippet') or ''

    if 'trustpilot.com' in url:
        rating = parse_rating_from_snippet(snippet)
        return {
            'source': 'trustpilot',
            'url': item.get('url', ''),
            'rating': rating,
            'has_complaints': False,
            'is_fda_warning': False,
        }

    if 'bbb.org' in url:
        has_complaints = 'complaint' in snippet.lower() or 'complaint' in title
        return {
            'source': 'bbb',
            'url': item.get('url', ''),
            'rating': None,
            'has_complaints': has_complaints,
            'is_fda_warning': False,
        }

    if 'fda.gov' in url:
        return {
            'source': 'fda',
            'url': item.get('url', ''),
            'rating': None,
            'has_complaints': False,
            'is_fda_warning': True,
        }

    return None


# ─── INSERT ───────────────────────────────────────────────────────────────────

def insert_reputation(conn, cur, vendor_id: int, signal: dict) -> None:
    cur.execute(
        """
        INSERT INTO vendor_reputation
            (vendor_id, source, url, rating, review_count)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            vendor_id,
            signal['source'],
            signal.get('url', ''),
            signal.get('rating'),
            signal.get('review_count', 0),
        ),
    )


def insert_fda_warning(conn, cur, vendor_id: int, url: str) -> None:
    cur.execute(
        """
        INSERT INTO fda_warnings (entity_type, entity_id, description, url)
        VALUES ('vendor', %s, 'FDA warning letter detected via SERP', %s)
        """,
        (vendor_id, url),
    )


# ─── MAIN ────────────────────────────────────────────────────────────────────

def run():
    conn = get_connection()
    cur = get_cursor(conn)

    print("\nSeeding vendors...")
    vendors = seed_vendors(conn, cur)

    print(f"\nFetching SERP reputation signals for {len(vendors)} vendors...")

    for vendor in vendors:
        vid = vendor['id']
        name = vendor['name']
        print(f"  {name} ...", end=' ', flush=True)

        items = fetch_serp_for_vendor(name)

        signals_found = 0
        fda_warnings = 0

        for item in items:
            signal = classify_item(item)
            if signal is None:
                continue

            if signal['is_fda_warning']:
                insert_fda_warning(conn, cur, vid, signal['url'])
                fda_warnings += 1
            else:
                insert_reputation(conn, cur, vid, signal)
                signals_found += 1

        conn.commit()
        print(f"{signals_found} signals, {fda_warnings} FDA warnings")

        time.sleep(2)

    cur.close()
    conn.close()
    print("\nDone.\n")


if __name__ == '__main__':
    run()
