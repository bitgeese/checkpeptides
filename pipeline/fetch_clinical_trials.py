"""Fetch clinical trial data from ClinicalTrials.gov v2 API for each peptide."""
import json
import time
import requests

from db import get_connection, get_cursor
from config import PEPTIDE_SEEDS, CLINICALTRIALS_BASE, slugify


def parse_ct_date(date_struct):
    """Convert ClinicalTrials date struct to ISO date string (YYYY-MM-DD)."""
    if not date_struct:
        return None
    date_str = date_struct.get('date', '')
    if not date_str:
        return None
    # API returns 'YYYY-MM' or 'YYYY-MM-DD'
    parts = date_str.split('-')
    if len(parts) == 2:
        return f"{date_str}-01"
    if len(parts) == 3:
        return date_str
    return None


def fetch_trials_for_term(term, page_size=50):
    """Query ClinicalTrials.gov v2 for a single search term. Returns list of study dicts."""
    params = {
        'query.term': term,
        'countTotal': 'true',
        'pageSize': page_size,
        'format': 'json',
    }
    try:
        resp = requests.get(CLINICALTRIALS_BASE, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        return data.get('studies', [])
    except Exception as e:
        print(f"  ClinicalTrials error for '{term}': {e}")
        return []


def extract_trial(study):
    """Extract relevant fields from a ClinicalTrials.gov v2 study object."""
    ps = study.get('protocolSection', {})
    id_module = ps.get('identificationModule', {})
    status_module = ps.get('statusModule', {})
    design_module = ps.get('designModule', {})
    conditions_module = ps.get('conditionsModule', {})
    sponsor_module = ps.get('sponsorCollaboratorsModule', {})

    nct_id = id_module.get('nctId')
    title = id_module.get('briefTitle')

    phases = design_module.get('phases', [])
    phase = ', '.join(phases) if phases else None

    status = status_module.get('overallStatus')

    conditions = conditions_module.get('conditions', [])

    enrollment_info = design_module.get('enrollmentInfo', {})
    enrollment = enrollment_info.get('count')

    lead_sponsor = sponsor_module.get('leadSponsor', {})
    sponsor = lead_sponsor.get('name')
    sponsor_type = lead_sponsor.get('class')  # e.g. 'INDUSTRY', 'NIH', 'OTHER'

    start_date = parse_ct_date(status_module.get('startDateStruct'))
    completion_date = parse_ct_date(status_module.get('completionDateStruct'))
    results_first_post = parse_ct_date(status_module.get('resultsFirstPostDateStruct'))
    results_available = results_first_post is not None

    return {
        'nct_id': nct_id,
        'title': title,
        'phase': phase,
        'status': status,
        'conditions': conditions,
        'enrollment': enrollment,
        'sponsor': sponsor,
        'sponsor_type': sponsor_type,
        'start_date': start_date,
        'completion_date': completion_date,
        'results_available': results_available,
    }


def upsert_trial(cur, peptide_id, trial):
    """Insert or update a single trial record."""
    cur.execute(
        """
        INSERT INTO clinical_trials (
            peptide_id, nct_id, title, phase, status, conditions,
            enrollment, sponsor, sponsor_type, start_date, completion_date, results_available
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (nct_id) DO UPDATE SET
            peptide_id      = EXCLUDED.peptide_id,
            title           = EXCLUDED.title,
            phase           = EXCLUDED.phase,
            status          = EXCLUDED.status,
            conditions      = EXCLUDED.conditions,
            enrollment      = EXCLUDED.enrollment,
            sponsor         = EXCLUDED.sponsor,
            sponsor_type    = EXCLUDED.sponsor_type,
            start_date      = EXCLUDED.start_date,
            completion_date = EXCLUDED.completion_date,
            results_available = EXCLUDED.results_available
        """,
        (
            peptide_id,
            trial['nct_id'],
            trial['title'],
            trial['phase'],
            trial['status'],
            json.dumps(trial['conditions']),
            trial['enrollment'],
            trial['sponsor'],
            trial['sponsor_type'],
            trial['start_date'],
            trial['completion_date'],
            trial['results_available'],
        ),
    )


def fetch_and_store(conn, peptide_id, name, aliases):
    """Fetch all trials for a peptide (name + aliases), deduplicate, insert, update count."""
    search_terms = [name] + (aliases or [])
    seen_nct_ids = set()
    all_trials = []

    for term in search_terms:
        studies = fetch_trials_for_term(term)
        time.sleep(0.5)
        for study in studies:
            t = extract_trial(study)
            if t['nct_id'] and t['nct_id'] not in seen_nct_ids:
                seen_nct_ids.add(t['nct_id'])
                all_trials.append(t)

    trial_count = len(all_trials)

    try:
        with get_cursor(conn) as cur:
            for trial in all_trials:
                upsert_trial(cur, peptide_id, trial)

            cur.execute(
                "UPDATE peptides SET trial_count = %s, updated_at = NOW() WHERE id = %s",
                (trial_count, peptide_id),
            )
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"  DB error for '{name}': {e}")
        return 0

    return trial_count


def get_peptide_rows(conn):
    """Return id, name, aliases for each seeded peptide."""
    slugs = [slugify(name) for name, *_ in PEPTIDE_SEEDS]
    with get_cursor(conn) as cur:
        cur.execute(
            "SELECT id, name, aliases FROM peptides WHERE slug = ANY(%s) ORDER BY name",
            (slugs,),
        )
        return cur.fetchall()


def main():
    conn = get_connection()
    try:
        peptides = get_peptide_rows(conn)
        print(f"Fetching clinical trials for {len(peptides)} peptides...\n")
        total_trials = 0
        for row in peptides:
            peptide_id = row['id']
            name = row['name']
            aliases = row['aliases'] or []
            print(f"{name}... ", end='', flush=True)
            count = fetch_and_store(conn, peptide_id, name, aliases)
            print(f"{count} trials")
            total_trials += count
        print(f"\nDone. {total_trials} total trial records stored.")
    finally:
        conn.close()


if __name__ == '__main__':
    main()
