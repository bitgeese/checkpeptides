"""Generate LLM comparison text for peptide pairs and insert into comparisons table."""
import time
import requests
from db import get_connection, get_cursor
from config import OPENROUTER_API_KEY, COMPARISON_PAIRS

OPENROUTER_URL = 'https://openrouter.ai/api/v1/chat/completions'
MODEL = 'google/gemini-2.0-flash-001'
RATE_LIMIT_SLEEP = 0.5


def openrouter_complete(prompt: str) -> str | None:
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
                'max_tokens': 500,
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


def lookup_peptide(slug: str, cur) -> dict | None:
    cur.execute(
        """
        SELECT id, name, slug, classification, regulatory_status,
               common_use_cases, paper_count, trust_score, trust_grade, evidence_level,
               (SELECT COUNT(*) FROM clinical_trials WHERE peptide_id = peptides.id) AS trial_count
        FROM peptides
        WHERE slug = %s
        """,
        (slug,),
    )
    return cur.fetchone()


def run():
    conn = get_connection()
    cur = get_cursor(conn)

    print(f"\nGenerating comparisons for {len(COMPARISON_PAIRS)} pairs...")

    for slug_a, slug_b in COMPARISON_PAIRS:
        peptide_a = lookup_peptide(slug_a, cur)
        peptide_b = lookup_peptide(slug_b, cur)

        if not peptide_a:
            print(f"  SKIP: peptide not found for slug '{slug_a}'")
            continue
        if not peptide_b:
            print(f"  SKIP: peptide not found for slug '{slug_b}'")
            continue

        # Skip if comparison already exists
        cur.execute(
            """
            SELECT id FROM comparisons
            WHERE (peptide_a_id = %s AND peptide_b_id = %s)
               OR (peptide_a_id = %s AND peptide_b_id = %s)
            """,
            (peptide_a['id'], peptide_b['id'],
             peptide_b['id'], peptide_a['id']),
        )
        if cur.fetchone():
            print(f"  SKIP: comparison {peptide_a['name']} vs {peptide_b['name']} already exists")
            continue

        print(f"  {peptide_a['name']} vs {peptide_b['name']} ...", end=' ', flush=True)

        prompt = (
            f"Compare {peptide_a['name']} and {peptide_b['name']} as peptides used in wellness and therapy.\n\n"
            f"{peptide_a['name']}: {peptide_a['classification'] or 'peptide'}, "
            f"{peptide_a['trial_count']} clinical trials, "
            f"{peptide_a['paper_count'] or 0} papers, "
            f"trust score {peptide_a['trust_score'] or 'N/A'} ({peptide_a['trust_grade'] or 'N/A'}), "
            f"evidence level: {peptide_a['evidence_level'] or 'unknown'}.\n\n"
            f"{peptide_b['name']}: {peptide_b['classification'] or 'peptide'}, "
            f"{peptide_b['trial_count']} clinical trials, "
            f"{peptide_b['paper_count'] or 0} papers, "
            f"trust score {peptide_b['trust_score'] or 'N/A'} ({peptide_b['trust_grade'] or 'N/A'}), "
            f"evidence level: {peptide_b['evidence_level'] or 'unknown'}.\n\n"
            "Write 3-4 sentences comparing their research backing, common uses, and regulatory status. "
            "Be factual. Do not give medical advice."
        )

        comparison_text = openrouter_complete(prompt)

        if comparison_text:
            slug = f"{slug_a}-vs-{slug_b}"
            cur.execute(
                """
                INSERT INTO comparisons
                    (peptide_a_id, peptide_b_id, slug, llm_comparison)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (slug) DO UPDATE
                    SET llm_comparison = EXCLUDED.llm_comparison
                """,
                (peptide_a['id'], peptide_b['id'], slug, comparison_text),
            )
            conn.commit()
            print("done")
        else:
            print("SKIPPED (no response)")

        time.sleep(RATE_LIMIT_SLEEP)

    cur.close()
    conn.close()
    print("\nDone.\n")


if __name__ == '__main__':
    run()
