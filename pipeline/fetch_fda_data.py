"""Fetch FDA adverse event data and drug label info from openFDA API."""
import json
import time
import requests

from db import get_connection, get_cursor
from config import PEPTIDE_SEEDS, OPENFDA_EVENTS, OPENFDA_LABELS, slugify


def fetch_ae_count(search_query):
    """Get total adverse event count for a search query. Returns int or 0."""
    params = {
        'search': search_query,
        'limit': 1,
    }
    try:
        resp = requests.get(OPENFDA_EVENTS, params=params, timeout=15)
        if resp.status_code == 404:
            return 0
        resp.raise_for_status()
        data = resp.json()
        return data.get('meta', {}).get('results', {}).get('total', 0)
    except Exception as e:
        if '404' not in str(e):
            print(f"  AE count error ({search_query[:60]}): {e}")
        return 0


def fetch_top_reactions(search_query, limit=10):
    """Get top reaction terms for a search query. Returns list of dicts [{term, count}]."""
    params = {
        'search': search_query,
        'count': 'patient.reaction.reactionmeddrapt.exact',
        'limit': limit,
    }
    try:
        resp = requests.get(OPENFDA_EVENTS, params=params, timeout=15)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        data = resp.json()
        results = data.get('results', [])
        return [{'term': r.get('term'), 'count': r.get('count')} for r in results]
    except Exception as e:
        if '404' not in str(e):
            print(f"  Reactions error ({search_query[:60]}): {e}")
        return []


def fetch_drug_label(name):
    """Check openFDA drug labels. Returns (has_label, has_boxed_warning)."""
    params = {
        'search': f'openfda.generic_name:"{name}"',
        'limit': 1,
    }
    try:
        resp = requests.get(OPENFDA_LABELS, params=params, timeout=15)
        if resp.status_code == 404:
            return False, False
        resp.raise_for_status()
        data = resp.json()
        results = data.get('results', [])
        if not results:
            return False, False
        label = results[0]
        has_boxed = bool(label.get('boxed_warning'))
        return True, has_boxed
    except Exception as e:
        if '404' not in str(e):
            print(f"  Label error ('{name}'): {e}")
        return False, False


def get_ae_data(name):
    """
    Get combined AE totals for a peptide by searching both
    openfda.generic_name and medicinalproduct fields.
    Returns (total_count, serious_count, top_reactions).
    """
    # Build search query for each field variant
    field_queries = [
        f'patient.drug.openfda.generic_name:"{name}"',
        f'patient.drug.medicinalproduct:"{name}"',
    ]

    best_total = 0
    best_serious = 0
    best_reactions = []

    for fq in field_queries:
        total = fetch_ae_count(fq)
        time.sleep(0.3)
        if total == 0:
            continue

        serious = fetch_ae_count(f'{fq}+AND+serious:1')
        time.sleep(0.3)

        reactions = fetch_top_reactions(fq)
        time.sleep(0.3)

        if total > best_total:
            best_total = total
            best_serious = serious
            best_reactions = reactions

    return best_total, best_serious, best_reactions


def upsert_fda_events(cur, peptide_id, total, serious, reactions, has_label, has_boxed):
    """Insert or update FDA events record for a peptide."""
    cur.execute(
        """
        INSERT INTO fda_events (
            peptide_id, report_count, serious_count, common_reactions,
            has_drug_label, has_black_box_warning
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (peptide_id) DO UPDATE SET
            report_count          = EXCLUDED.report_count,
            serious_count         = EXCLUDED.serious_count,
            common_reactions      = EXCLUDED.common_reactions,
            has_drug_label        = EXCLUDED.has_drug_label,
            has_black_box_warning = EXCLUDED.has_black_box_warning,
            last_updated          = NOW()
        """,
        (
            peptide_id,
            total,
            serious,
            json.dumps(reactions),
            has_label,
            has_boxed,
        ),
    )


def fetch_and_store(conn, peptide_id, name):
    """Fetch FDA data for one peptide and store results."""
    total, serious, reactions = get_ae_data(name)

    has_label, has_boxed = fetch_drug_label(name)
    time.sleep(0.3)

    try:
        with get_cursor(conn) as cur:
            upsert_fda_events(cur, peptide_id, total, serious, reactions, has_label, has_boxed)

            cur.execute(
                """
                UPDATE peptides SET
                    fda_adverse_event_count = %s,
                    fda_serious_ae_count    = %s,
                    updated_at              = NOW()
                WHERE id = %s
                """,
                (total, serious, peptide_id),
            )
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"  DB error for '{name}': {e}")
        return 0, 0

    return total, serious


def get_peptide_rows(conn):
    """Return id, name for each seeded peptide."""
    slugs = [slugify(seed[0]) for seed in PEPTIDE_SEEDS]
    with get_cursor(conn) as cur:
        cur.execute(
            "SELECT id, name FROM peptides WHERE slug = ANY(%s) ORDER BY name",
            (slugs,),
        )
        return cur.fetchall()


def main():
    conn = get_connection()
    try:
        peptides = get_peptide_rows(conn)
        print(f"Fetching FDA data for {len(peptides)} peptides...\n")
        for row in peptides:
            peptide_id = row['id']
            name = row['name']
            print(f"{name}... ", end='', flush=True)
            total, serious = fetch_and_store(conn, peptide_id, name)
            print(f"{total} AE reports ({serious} serious)")
        print("\nDone.")
    finally:
        conn.close()


if __name__ == '__main__':
    main()
