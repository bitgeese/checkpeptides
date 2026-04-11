"""Enrich peptides, clinics, and cities with LLM-generated summaries via OpenRouter."""
import json
import time
import requests
from db import get_connection, get_cursor
from config import OPENROUTER_API_KEY

OPENROUTER_URL = 'https://openrouter.ai/api/v1/chat/completions'
MODEL = 'google/gemini-2.0-flash-001'
RATE_LIMIT_SLEEP = 0.5


def openrouter_complete(prompt: str) -> str | None:
    """Send a chat completion request, return the text or None on error."""
    try:
        resp = requests.post(
            OPENROUTER_URL,
            headers={
                'Authorization': f'Bearer {OPENROUTER_API_KEY}',
                'Content-Type': 'application/json',
            },
            json={
                'model': MODEL,
                'messages': [{'role': 'user', 'content': prompt}],
                'max_tokens': 300,
                'temperature': 0.3,
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        choices = data.get('choices', [])
        if choices:
            return choices[0].get('message', {}).get('content', '').strip()
    except Exception as e:
        print(f"    OpenRouter error: {e}")
    return None


# ─── PEPTIDES ─────────────────────────────────────────────────────────────────

def enrich_peptides(conn, cur) -> None:
    cur.execute(
        """
        SELECT p.id, p.name, p.classification, p.regulatory_status,
               p.common_use_cases, p.paper_count,
               (SELECT COUNT(*) FROM clinical_trials WHERE peptide_id = p.id) AS trial_count
        FROM peptides p
        WHERE p.llm_summary IS NULL OR p.llm_summary = ''
        """
    )
    peptides = cur.fetchall()
    print(f"\nEnriching {len(peptides)} peptides...")

    for p in peptides:
        use_cases_raw = p['common_use_cases'] or []
        if isinstance(use_cases_raw, str):
            use_cases_raw = json.loads(use_cases_raw)
        use_cases_str = ', '.join(use_cases_raw) if use_cases_raw else 'general wellness'

        prompt = (
            f"Write a 2-3 sentence factual summary of {p['name']}, "
            f"a {p['classification'] or 'peptide'}. "
            f"It has {p['trial_count']} clinical trials, {p['paper_count'] or 0} research papers, "
            f"and is {p['regulatory_status'] or 'unregulated'}. "
            f"Common uses: {use_cases_str}. "
            "Be factual and cite the data. Do not give medical advice."
        )

        summary = openrouter_complete(prompt)
        if summary:
            cur.execute(
                "UPDATE peptides SET llm_summary = %s WHERE id = %s",
                (summary, p['id']),
            )
            conn.commit()
            print(f"  {p['name']}: done")
        else:
            print(f"  {p['name']}: SKIPPED (no response)")

        time.sleep(RATE_LIMIT_SLEEP)


# ─── CLINICS ──────────────────────────────────────────────────────────────────

def enrich_clinics(conn, cur) -> None:
    cur.execute(
        """
        SELECT cl.id, cl.name, cl.google_rating, cl.google_review_count,
               ci.name AS city_name, s.name AS state_name
        FROM clinics cl
        JOIN cities ci ON cl.city_id = ci.id
        JOIN states s ON cl.state_id = s.id
        WHERE cl.description IS NULL OR cl.description = ''
        """
    )
    clinics = cur.fetchall()
    print(f"\nEnriching {len(clinics)} clinics...")

    for c in clinics:
        rating = f"{c['google_rating']:.1f}" if c['google_rating'] else 'unknown'
        review_count = c['google_review_count'] or 0

        prompt = (
            f"Write a 2-3 sentence description of {c['name']}, "
            f"a peptide therapy clinic in {c['city_name']}, {c['state_name']}. "
            f"They have a {rating}/5 rating with {review_count} reviews. "
            "Keep it factual and professional."
        )

        summary = openrouter_complete(prompt)
        if summary:
            cur.execute(
                "UPDATE clinics SET description = %s WHERE id = %s",
                (summary, c['id']),
            )
            conn.commit()
            print(f"  {c['name']} ({c['city_name']}): done")
        else:
            print(f"  {c['name']}: SKIPPED (no response)")

        time.sleep(RATE_LIMIT_SLEEP)


# ─── VENDORS ─────────────────────────────────────────────────────────────────

def enrich_vendors(conn, cur) -> None:
    cur.execute(
        """
        SELECT v.id, v.name, v.website, v.trust_score, v.trust_grade,
               v.transparency_score, v.reputation_score, v.compliance_score,
               v.coa_available, v.hplc_testing, v.years_in_business,
               v.fda_warnings_count
        FROM vendors v
        WHERE v.llm_summary IS NULL OR v.llm_summary = ''
        """
    )
    vendors = cur.fetchall()
    print(f"\nEnriching {len(vendors)} vendors...")

    for v in vendors:
        testing = []
        if v['coa_available']:
            testing.append('COA available')
        if v['hplc_testing']:
            testing.append('HPLC testing')
        testing_str = ', '.join(testing) if testing else 'no public testing info'
        years = f"{v['years_in_business']} years in business" if v['years_in_business'] else 'unknown tenure'
        warnings = f"{v['fda_warnings_count']} FDA warning(s)" if v['fda_warnings_count'] else 'no FDA warnings'

        prompt = (
            f"Write a 2-3 sentence factual summary of {v['name']} ({v['website'] or 'website unknown'}), "
            f"a peptide vendor. Trust score: {v['trust_score'] or 'N/A'} ({v['trust_grade'] or 'N/A'}). "
            f"Testing: {testing_str}. {years}. {warnings}. "
            "Be factual and neutral. Do not endorse or recommend."
        )

        summary = openrouter_complete(prompt)
        if summary:
            cur.execute(
                "UPDATE vendors SET llm_summary = %s WHERE id = %s",
                (summary, v['id']),
            )
            conn.commit()
            print(f"  {v['name']}: done")
        else:
            print(f"  {v['name']}: SKIPPED (no response)")

        time.sleep(RATE_LIMIT_SLEEP)


# ─── CITIES ───────────────────────────────────────────────────────────────────

def enrich_cities(conn, cur) -> None:
    cur.execute(
        """
        SELECT ci.id, ci.name, s.name AS state_name, ci.clinic_count
        FROM cities ci
        JOIN states s ON ci.state_id = s.id
        WHERE ci.intro_text IS NULL OR ci.intro_text = ''
        """
    )
    cities = cur.fetchall()
    print(f"\nEnriching {len(cities)} cities...")

    for city in cities:
        clinic_count = city['clinic_count'] or 0

        intro_prompt = (
            f"Write a 2-3 sentence introduction for a directory of peptide therapy clinics "
            f"in {city['name']}, {city['state_name']}. "
            f"There are {clinic_count} clinics listed. "
            "Be factual and informative, suitable for an SEO directory page."
        )
        meta_title_prompt = (
            f"Write a concise SEO meta title (under 60 characters) for a page listing "
            f"peptide therapy clinics in {city['name']}, {city['state_name']}."
        )
        meta_desc_prompt = (
            f"Write an SEO meta description (under 155 characters) for a page listing "
            f"peptide therapy clinics in {city['name']}, {city['state_name']}. "
            f"There are {clinic_count} clinics listed."
        )

        intro_text = openrouter_complete(intro_prompt)
        time.sleep(RATE_LIMIT_SLEEP)
        meta_title = openrouter_complete(meta_title_prompt)
        time.sleep(RATE_LIMIT_SLEEP)
        meta_description = openrouter_complete(meta_desc_prompt)
        time.sleep(RATE_LIMIT_SLEEP)

        if intro_text or meta_title or meta_description:
            cur.execute(
                """
                UPDATE cities
                SET intro_text = COALESCE(%s, intro_text),
                    meta_title = COALESCE(%s, meta_title),
                    meta_description = COALESCE(%s, meta_description)
                WHERE id = %s
                """,
                (intro_text, meta_title, meta_description, city['id']),
            )
            conn.commit()
            print(f"  {city['name']}, {city['state_name']}: done")
        else:
            print(f"  {city['name']}: SKIPPED (no response)")


# ─── MAIN ────────────────────────────────────────────────────────────────────

def run():
    conn = get_connection()
    cur = get_cursor(conn)

    enrich_peptides(conn, cur)
    enrich_vendors(conn, cur)
    enrich_clinics(conn, cur)
    enrich_cities(conn, cur)

    cur.close()
    conn.close()
    print("\nDone.\n")


if __name__ == '__main__':
    run()
