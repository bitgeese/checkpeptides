"""Generate deep editorial content for peptide pages to fix Google indexing.

Problem: 30/36 peptide pages are "Discovered - currently not indexed" because
they have ~200 words of unique text and templated FAQ answers. Google treats
them as thin/doorway pages.

Fix: Generate 400-500 word unique overview (llm_analysis) and 5 unique FAQ
pairs (llm_faqs) per peptide using trial/paper/FDA data as context.
"""
import json
import time
import requests
from db import get_connection, get_cursor
from config import OPENROUTER_API_KEY

OPENROUTER_URL = 'https://openrouter.ai/api/v1/chat/completions'
MODEL = 'google/gemini-2.0-flash-001'
RATE_LIMIT_SLEEP = 1.0  # slower than normal enrichment — longer outputs


def openrouter_complete(prompt: str, max_tokens: int = 1500) -> str | None:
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
                'max_tokens': max_tokens,
                'temperature': 0.4,
            },
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        choices = data.get('choices', [])
        if choices:
            return choices[0].get('message', {}).get('content', '').strip()
    except Exception as e:
        print(f"    OpenRouter error: {e}")
    return None


def _format_reactions(raw, limit: int = 5) -> str:
    """Turn common_reactions JSONB into a human-readable string.

    Expected shape: list of {term, count} dicts. Also tolerates plain string
    lists (for forward-compat) or JSON strings. Returns '' when empty.
    """
    if not raw:
        return ''
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return ''
    if not isinstance(raw, list):
        return ''
    terms: list[str] = []
    for entry in raw[:limit]:
        if isinstance(entry, dict):
            term = entry.get('term') or entry.get('name')
            if term:
                terms.append(str(term).lower())
        elif isinstance(entry, str):
            terms.append(entry.lower())
    return ', '.join(terms)


def get_peptide_context(cur, peptide_id: int) -> dict:
    """Gather all available data for a peptide to use as LLM context."""
    # Top trials
    cur.execute(
        """SELECT title, phase, status, sponsor, enrollment
        FROM clinical_trials WHERE peptide_id = %s
        ORDER BY phase DESC, enrollment DESC NULLS LAST LIMIT 5""",
        (peptide_id,)
    )
    trials = cur.fetchall()

    # Top papers
    cur.execute(
        """SELECT title, journal, citation_count, study_type
        FROM research_papers WHERE peptide_id = %s
        ORDER BY citation_count DESC NULLS LAST LIMIT 5""",
        (peptide_id,)
    )
    papers = cur.fetchall()

    # FDA data
    cur.execute(
        """SELECT report_count, serious_count, common_reactions,
                  has_black_box_warning, has_active_recall
        FROM fda_events WHERE peptide_id = %s""",
        (peptide_id,)
    )
    fda = cur.fetchone()

    return {'trials': trials, 'papers': papers, 'fda': fda}


def generate_overview(peptide: dict, context: dict) -> str | None:
    """Generate a 400-500 word editorial overview."""
    trials_text = ""
    if context['trials']:
        trials_text = "Key clinical trials:\n"
        for t in context['trials']:
            trials_text += f"- {t['title']} (Phase {t['phase']}, {t['status']}, sponsor: {t['sponsor']}, n={t['enrollment']})\n"

    papers_text = ""
    if context['papers']:
        papers_text = "Key research papers:\n"
        for p in context['papers']:
            papers_text += f"- {p['title']} ({p['journal']}, {p['citation_count']} citations, {p['study_type']})\n"

    fda_text = ""
    if context['fda']:
        f = context['fda']
        reactions = _format_reactions(f.get('common_reactions'), limit=5) or 'N/A'
        warnings_bits = []
        if f.get('has_black_box_warning'):
            warnings_bits.append('carries an FDA black box warning')
        if f.get('has_active_recall'):
            warnings_bits.append('has an active FDA recall')
        warnings = ('; ' + '; '.join(warnings_bits)) if warnings_bits else ''
        fda_text = (
            f"FDA adverse event data: {f.get('report_count', 0)} total reports, "
            f"{f.get('serious_count', 0)} classified serious. "
            f"Most common reactions: {reactions}{warnings}."
        )

    use_cases = peptide['common_use_cases'] or []
    if isinstance(use_cases, str):
        use_cases = json.loads(use_cases)
    use_str = ', '.join(use_cases) if use_cases else 'general research'

    prompt = f"""Write a detailed, factual editorial overview of {peptide['name']} for a peptide trust verification website. This is NOT a medical advice page — it's a data-driven consumer research resource.

Peptide: {peptide['name']}
Classification: {peptide['classification'] or 'peptide'}
FDA approved: {'Yes' if peptide['is_fda_approved'] else 'No'}
Category 2 (banned from compounding): {'Yes' if peptide['is_category_2'] else 'No'}
Regulatory status: {peptide['regulatory_status'] or 'unregulated'}
Trust score: {peptide['trust_score']}/100 (grade: {peptide['trust_grade']})
Research score: {peptide['research_score']}
Safety score: {peptide['safety_score']}
Clinical trials: {peptide['trial_count']}
Research papers: {peptide['paper_count']}
Common uses: {use_str}
{trials_text}
{papers_text}
{fda_text}

Requirements:
- Write 400-500 words (IMPORTANT: must be at least 400 words)
- Cover: what it is, how it works (mechanism), current research landscape, safety profile, regulatory status, and who typically uses it
- Reference specific trial data and paper findings where available
- Be factual and neutral — no medical advice, no recommendations
- Write in third person, professional tone
- Do NOT use markdown headers or bullet points — write flowing paragraphs
- Do NOT start with "## Overview" or any header — just start writing
- End with a sentence about the current state of research or regulatory outlook"""

    return openrouter_complete(prompt, max_tokens=1200)


def generate_faqs(peptide: dict, context: dict) -> list[dict] | None:
    """Generate 5 unique FAQ Q&A pairs specific to this peptide."""
    use_cases = peptide['common_use_cases'] or []
    if isinstance(use_cases, str):
        use_cases = json.loads(use_cases)
    use_str = ', '.join(use_cases) if use_cases else 'general research'

    trial_info = ""
    if context['trials']:
        trial_info = f"Has {peptide['trial_count']} clinical trials. "
        phases = [t['phase'] for t in context['trials'] if t.get('phase')]
        if phases:
            trial_info += f"Trial phases include: {', '.join(set(phases))}. "

    fda_info = ""
    if context['fda'] and context['fda'].get('report_count'):
        f = context['fda']
        reactions = _format_reactions(f.get('common_reactions'), limit=3) or 'various'
        fda_info = f"FDA adverse events: {f['report_count']} reports, most common: {reactions}. "

    prompt = f"""Generate exactly 5 unique FAQ question-answer pairs for {peptide['name']} on a peptide trust verification website.

Context:
- Classification: {peptide['classification'] or 'peptide'}
- FDA approved: {'Yes' if peptide['is_fda_approved'] else 'No'}
- Category 2 banned: {'Yes' if peptide['is_category_2'] else 'No'}
- Trust score: {peptide['trust_score']}/100
- Common uses: {use_str}
- {trial_info}
- {fda_info}
- Research papers: {peptide['paper_count']}

Requirements:
- Each question must be SPECIFIC to {peptide['name']} — not generic questions with the name swapped in
- Questions should cover: mechanism/how it works, safety concerns specific to this peptide, legal/regulatory status details, how it compares to alternatives, and practical research considerations
- Answers should be 60-100 words each, factual, citing the data above where relevant
- Do NOT include generic questions like "Is X FDA approved?" or "What is the trust score?" — those are already on the page
- Write questions a real consumer researching this peptide would ask
- Return ONLY valid JSON array, no markdown, no explanation

Format:
[
  {{"question": "...", "answer": "..."}},
  {{"question": "...", "answer": "..."}},
  {{"question": "...", "answer": "..."}},
  {{"question": "...", "answer": "..."}},
  {{"question": "...", "answer": "..."}}
]"""

    raw = openrouter_complete(prompt, max_tokens=1200)
    if not raw:
        return None

    # Strip markdown code fences if present
    raw = raw.strip()
    if raw.startswith('```'):
        raw = raw.split('\n', 1)[1] if '\n' in raw else raw[3:]
    if raw.endswith('```'):
        raw = raw[:-3]
    raw = raw.strip()

    try:
        faqs = json.loads(raw)
        if isinstance(faqs, list) and len(faqs) >= 3:
            return [
                {'question': f['question'], 'answer': f['answer']}
                for f in faqs[:5]
                if 'question' in f and 'answer' in f
            ]
    except json.JSONDecodeError as e:
        print(f"    JSON parse error: {e}")
    return None


def run(force: bool = False):
    conn = get_connection()
    cur = get_cursor(conn)

    where = "" if force else "WHERE p.llm_analysis IS NULL OR p.llm_analysis = ''"
    cur.execute(f"""
        SELECT p.id, p.name, p.slug, p.classification, p.regulatory_status,
               p.common_use_cases, p.is_fda_approved, p.is_category_2,
               p.trust_score, p.trust_grade, p.research_score, p.safety_score,
               p.trial_count, p.paper_count
        FROM peptides p
        {where}
        ORDER BY p.trust_score DESC NULLS LAST
    """)
    peptides = cur.fetchall()
    print(f"\nGenerating deep content for {len(peptides)} peptides...")

    for i, p in enumerate(peptides, 1):
        print(f"\n[{i}/{len(peptides)}] {p['name']} (slug: {p['slug']})")

        ctx = get_peptide_context(cur, p['id'])

        # Generate overview
        print(f"  Generating overview...")
        overview = generate_overview(p, ctx)
        if overview:
            word_count = len(overview.split())
            print(f"  Overview: {word_count} words")
            if word_count < 200:
                print(f"  WARNING: overview too short ({word_count} words), skipping")
                overview = None
        else:
            print(f"  Overview: FAILED")

        time.sleep(RATE_LIMIT_SLEEP)

        # Generate FAQs
        print(f"  Generating FAQs...")
        faqs = generate_faqs(p, ctx)
        if faqs:
            print(f"  FAQs: {len(faqs)} pairs")
        else:
            print(f"  FAQs: FAILED")

        time.sleep(RATE_LIMIT_SLEEP)

        # Save to DB
        if overview or faqs:
            updates = []
            params = []
            if overview:
                updates.append("llm_analysis = %s")
                params.append(overview)
            if faqs:
                updates.append("llm_faqs = %s")
                params.append(json.dumps(faqs))
            params.append(p['id'])

            cur.execute(
                f"UPDATE peptides SET {', '.join(updates)} WHERE id = %s",
                params,
            )
            conn.commit()
            print(f"  Saved to DB")
        else:
            print(f"  SKIPPED (no content generated)")

    cur.close()
    conn.close()
    print(f"\nDone. Enriched {len(peptides)} peptides.\n")


if __name__ == '__main__':
    import sys
    force = '--force' in sys.argv
    run(force=force)
