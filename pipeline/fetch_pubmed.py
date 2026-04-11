"""Fetch research paper counts and key studies from PubMed E-utilities."""
import json
import time
import requests

from db import get_connection, get_cursor
from config import PEPTIDE_SEEDS, PUBMED_SEARCH, PUBMED_SUMMARY, NCBI_API_KEY, slugify


def build_search_query(name, aliases):
    """Build a PubMed search query string from name + aliases."""
    terms = [f'"{name}"'] + [f'"{a}"' for a in (aliases or [])]
    return ' OR '.join(terms)


def esearch(query, retmax=20):
    """Run PubMed esearch. Returns (pmids, total_count)."""
    params = {
        'db': 'pubmed',
        'term': query,
        'retmode': 'json',
        'retmax': retmax,
        'usehistory': 'n',
    }
    if NCBI_API_KEY:
        params['api_key'] = NCBI_API_KEY

    try:
        resp = requests.get(PUBMED_SEARCH, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        result = data.get('esearchresult', {})
        pmids = result.get('idlist', [])
        total = int(result.get('count', 0))
        return pmids, total
    except Exception as e:
        print(f"  esearch error: {e}")
        return [], 0


def esummary(pmids):
    """Fetch summaries for a list of PMIDs. Returns list of summary dicts."""
    if not pmids:
        return []

    params = {
        'db': 'pubmed',
        'id': ','.join(pmids),
        'retmode': 'json',
    }
    if NCBI_API_KEY:
        params['api_key'] = NCBI_API_KEY

    try:
        resp = requests.get(PUBMED_SUMMARY, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        result = data.get('result', {})
        uids = result.get('uids', [])
        return [result[uid] for uid in uids if uid in result]
    except Exception as e:
        print(f"  esummary error: {e}")
        return []


def determine_study_type(pubtype_list):
    """Map PubMed publication types to study_type value."""
    if not pubtype_list:
        return 'unknown'
    types_lower = [t.lower() for t in pubtype_list]
    for t in types_lower:
        if t in ('meta-analysis', 'systematic review'):
            return 'review'
    for t in types_lower:
        if t in ('clinical trial', 'randomized controlled trial'):
            return 'human'
    for t in types_lower:
        if t == 'review':
            return 'review'
    return 'unknown'


def parse_pub_date(summary):
    """Extract a YYYY-MM-DD date string from a summary dict."""
    # epubdate or pubdate — format varies: 'YYYY Mon DD', 'YYYY', 'YYYY Mon'
    raw = summary.get('epubdate') or summary.get('pubdate') or ''
    if not raw:
        return None
    parts = raw.split()
    if not parts:
        return None

    year = parts[0] if parts else None
    if not year or not year.isdigit():
        return None

    month_map = {
        'jan': '01', 'feb': '02', 'mar': '03', 'apr': '04',
        'may': '05', 'jun': '06', 'jul': '07', 'aug': '08',
        'sep': '09', 'oct': '10', 'nov': '11', 'dec': '12',
    }
    month = '01'
    day = '01'
    if len(parts) >= 2:
        m = month_map.get(parts[1].lower()[:3])
        if m:
            month = m
    if len(parts) >= 3:
        d = parts[2].zfill(2)
        if d.isdigit():
            day = d

    return f"{year}-{month}-{day}"


def upsert_paper(cur, peptide_id, summary):
    """Insert or update a single research paper record."""
    pmid = str(summary.get('uid', ''))
    if not pmid:
        return None

    title = summary.get('title', '')
    journal = summary.get('source', '')
    pub_date = parse_pub_date(summary)

    # Authors: list of dicts with 'name'
    authors_raw = summary.get('authors', [])
    authors = [a.get('name', '') for a in authors_raw if a.get('name')]

    citation_count = None
    pmcrefcount = summary.get('pmcrefcount')
    if pmcrefcount is not None:
        try:
            citation_count = int(pmcrefcount)
        except (ValueError, TypeError):
            pass

    pubtype_list = summary.get('pubtype', [])
    study_type = determine_study_type(pubtype_list)
    has_abstract = bool(summary.get('hasabstract', 0))

    cur.execute(
        """
        INSERT INTO research_papers (
            peptide_id, pmid, title, journal, pub_date, authors,
            citation_count, study_type, has_abstract
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (pmid) DO UPDATE SET
            peptide_id     = EXCLUDED.peptide_id,
            title          = EXCLUDED.title,
            journal        = EXCLUDED.journal,
            pub_date       = EXCLUDED.pub_date,
            authors        = EXCLUDED.authors,
            citation_count = EXCLUDED.citation_count,
            study_type     = EXCLUDED.study_type,
            has_abstract   = EXCLUDED.has_abstract
        RETURNING study_type
        """,
        (
            peptide_id, pmid, title, journal, pub_date, authors,
            citation_count, study_type, has_abstract,
        ),
    )
    result = cur.fetchone()
    return result['study_type'] if result else study_type


def fetch_and_store(conn, peptide_id, name, aliases):
    """Fetch PubMed data for one peptide, store papers, update peptide counts."""
    query = build_search_query(name, aliases)

    pmids, total_count = esearch(query, retmax=20)
    time.sleep(0.4)

    summaries = esummary(pmids)
    time.sleep(0.4)

    human_count = 0
    animal_count = 0

    try:
        with get_cursor(conn) as cur:
            for summary in summaries:
                st = upsert_paper(cur, peptide_id, summary)
                if st == 'human':
                    human_count += 1

            cur.execute(
                """
                UPDATE peptides SET
                    paper_count       = %s,
                    human_study_count = %s,
                    animal_study_count = %s,
                    updated_at        = NOW()
                WHERE id = %s
                """,
                (total_count, human_count, animal_count, peptide_id),
            )
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"  DB error for '{name}': {e}")
        return 0, 0, 0

    return total_count, human_count, animal_count


def get_peptide_rows(conn):
    """Return id, name, aliases for each seeded peptide."""
    slugs = [slugify(seed[0]) for seed in PEPTIDE_SEEDS]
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
        print(f"Fetching PubMed data for {len(peptides)} peptides...\n")
        for row in peptides:
            peptide_id = row['id']
            name = row['name']
            aliases = row['aliases'] or []
            print(f"{name}... ", end='', flush=True)
            total, human, animal = fetch_and_store(conn, peptide_id, name, aliases)
            print(f"{total} papers ({human} human studies)")
        print("\nDone.")
    finally:
        conn.close()


if __name__ == '__main__':
    main()
