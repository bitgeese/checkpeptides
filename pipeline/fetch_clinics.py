"""Fetch peptide therapy clinics via DataForSEO Google Maps SERP API."""
import base64
import time
import requests
from db import get_connection, get_cursor
from config import (
    DATAFORSEO_LOGIN,
    DATAFORSEO_PASSWORD,
    CLINIC_SEARCH_QUERIES,
    STATES,
    TARGET_CITIES,
    slugify,
)

MAPS_SERP_URL = 'https://api.dataforseo.com/v3/serp/google/maps/live/advanced'

_auth_token = base64.b64encode(f"{DATAFORSEO_LOGIN}:{DATAFORSEO_PASSWORD}".encode()).decode()
HEADERS = {
    'Authorization': f'Basic {_auth_token}',
    'Content-Type': 'application/json',
}


def seed_states(conn, cur):
    state_ids = {}
    for state_name, (abbr, slug) in STATES.items():
        cur.execute(
            "INSERT INTO states (name, abbreviation, slug) VALUES (%s, %s, %s) ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name RETURNING id",
            (state_name, abbr, slug),
        )
        state_ids[state_name] = cur.fetchone()['id']
    conn.commit()
    print(f"  Seeded {len(state_ids)} states.")
    return state_ids


def seed_cities(conn, cur, state_ids):
    city_ids = {}
    for city in TARGET_CITIES:
        state_id = state_ids.get(city['state'])
        if not state_id:
            continue
        slug = slugify(f"{city['name']}-{city['state']}")
        cur.execute(
            "INSERT INTO cities (name, state_id, slug, lat, lng) VALUES (%s, %s, %s, %s, %s) ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name RETURNING id",
            (city['name'], state_id, slug, city['lat'], city['lng']),
        )
        city_ids[(city['name'], city['state'])] = cur.fetchone()['id']
    conn.commit()
    print(f"  Seeded {len(city_ids)} cities.")
    return city_ids


def fetch_maps_serp(keyword, location_name, retries=3):
    """Search Google Maps via DataForSEO SERP API."""
    for attempt in range(1, retries + 1):
        try:
            payload = [{
                "keyword": keyword,
                "location_name": location_name,
                "language_code": "en",
                "device": "desktop",
                "depth": 60,
            }]
            resp = requests.post(MAPS_SERP_URL, json=payload, headers=HEADERS, timeout=90)
            resp.raise_for_status()
            data = resp.json()

            clinics = []
            for task in (data.get('tasks') or []):
                for result in (task.get('result') or []):
                    if not result or not isinstance(result, dict):
                        continue
                    for item in (result.get('items') or []):
                        if not item or not isinstance(item, dict):
                            continue
                        if item.get('type') != 'maps_search':
                            continue
                        rating = item.get('rating') or {}
                        clinics.append({
                            'name': (item.get('title') or '').strip(),
                            'address': item.get('address') or '',
                            'phone': item.get('phone') or '',
                            'website': item.get('url') or '',
                            'lat': item.get('latitude'),
                            'lng': item.get('longitude'),
                            'google_rating': rating.get('value') if isinstance(rating, dict) else None,
                            'google_review_count': (rating.get('votes_count', 0) if isinstance(rating, dict) else 0) or 0,
                            'google_cid': item.get('cid') or '',
                        })
            return clinics

        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            if attempt < retries:
                time.sleep(5 * attempt)
            else:
                return []
        except Exception as e:
            print(f"    ERROR: {e}")
            return []


def upsert_clinic(cur, clinic, city_id, state_id, city_name):
    if not clinic['name']:
        return
    slug = slugify(f"{clinic['name']}-{city_name}")
    cur.execute(
        """
        INSERT INTO clinics (name, slug, city_id, state_id, address, phone, website,
                            lat, lng, google_rating, google_review_count, google_cid)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (slug) DO UPDATE SET
            google_rating = COALESCE(EXCLUDED.google_rating, clinics.google_rating),
            google_review_count = GREATEST(EXCLUDED.google_review_count, clinics.google_review_count),
            address = COALESCE(NULLIF(EXCLUDED.address, ''), clinics.address),
            phone = COALESCE(NULLIF(EXCLUDED.phone, ''), clinics.phone),
            website = COALESCE(NULLIF(EXCLUDED.website, ''), clinics.website)
        """,
        (clinic['name'], slug, city_id, state_id, clinic['address'], clinic['phone'],
         clinic['website'], clinic['lat'], clinic['lng'], clinic['google_rating'],
         clinic['google_review_count'], clinic['google_cid']),
    )


def update_counts(conn, cur):
    cur.execute("UPDATE cities c SET clinic_count = (SELECT COUNT(*) FROM clinics WHERE city_id = c.id)")
    cur.execute("""
        UPDATE states s SET
            clinic_count = (SELECT COUNT(*) FROM clinics WHERE state_id = s.id),
            city_count = (SELECT COUNT(*) FROM cities WHERE state_id = s.id AND clinic_count > 0)
    """)
    conn.commit()


def run():
    conn = get_connection()
    cur = get_cursor(conn)

    print("Seeding states...")
    state_ids = seed_states(conn, cur)
    print("Seeding cities...")
    city_ids = seed_cities(conn, cur, state_ids)

    total = 0
    print(f"\nFetching clinics for {len(TARGET_CITIES)} cities...")

    for city in TARGET_CITIES:
        key = (city['name'], city['state'])
        city_id = city_ids.get(key)
        state_id = state_ids.get(city['state'])
        if not city_id or not state_id:
            continue

        city_name = city['name']
        state_name = city['state']
        location = f"{city_name},{state_name},United States"
        city_total = 0

        for query_template in CLINIC_SEARCH_QUERIES:
            query = query_template.format(city=city_name)
            clinics = fetch_maps_serp(query, location)
            for clinic in clinics:
                upsert_clinic(cur, clinic, city_id, state_id, city_name)
                city_total += 1
            time.sleep(1.5)

        conn.commit()
        total += city_total
        print(f"  {city_name}, {state_name} ... {city_total} clinics", flush=True)

    print(f"\nTotal: {total} clinics")
    print("Updating counts...")
    update_counts(conn, cur)
    cur.close()
    conn.close()
    print("Done.")


if __name__ == '__main__':
    run()
