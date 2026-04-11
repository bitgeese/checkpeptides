"""Compute trust scores for peptides and vendors."""
import sys
from db import get_connection, get_cursor


# ─── GRADE CONVERSION ────────────────────────────────────────────────────────

def score_to_grade(score: float) -> str:
    if score >= 90: return 'A+'
    if score >= 85: return 'A'
    if score >= 80: return 'A-'
    if score >= 75: return 'B+'
    if score >= 70: return 'B'
    if score >= 65: return 'B-'
    if score >= 60: return 'C+'
    if score >= 55: return 'C'
    if score >= 50: return 'C-'
    if score >= 45: return 'D+'
    if score >= 40: return 'D'
    if score >= 35: return 'D-'
    return 'F'


# ─── PEPTIDE SCORING ─────────────────────────────────────────────────────────

def compute_peptide_research_score(peptide_id: int, cur) -> float:
    """Research score 0-100 based on clinical trial phases and paper counts."""
    cur.execute(
        "SELECT phase, status FROM clinical_trials WHERE peptide_id = %s",
        (peptide_id,),
    )
    trials = cur.fetchall()

    phase3_completed = sum(
        1 for t in trials
        if t['phase'] and '3' in str(t['phase'])
        and t['status'] and 'completed' in str(t['status']).lower()
    )
    phase12 = sum(
        1 for t in trials
        if t['phase'] and any(p in str(t['phase']) for p in ('1', '2'))
        and not (t['phase'] and '3' in str(t['phase']))
    )

    cur.execute(
        "SELECT paper_count, human_study_count FROM peptides WHERE id = %s",
        (peptide_id,),
    )
    row = cur.fetchone()
    paper_count = row['paper_count'] or 0
    human_study_count = row['human_study_count'] or 0
    other_papers = max(0, paper_count - human_study_count)

    score = 0.0
    score += min(phase3_completed * 25, 50)
    score += min(phase12 * 10, 30)
    score += min(human_study_count * 2, 20)
    score += min(other_papers * 0.5, 10)

    return min(score, 100.0)


def compute_peptide_safety_score(peptide_id: int, cur) -> float:
    """Safety score 0-100, split between FDA-approved and research peptide tracks."""
    cur.execute(
        """
        SELECT is_fda_approved, is_category_2, paper_count, human_study_count
        FROM peptides WHERE id = %s
        """,
        (peptide_id,),
    )
    peptide = cur.fetchone()
    is_fda = peptide['is_fda_approved']
    is_cat2 = peptide['is_category_2']
    paper_count = peptide['paper_count'] or 0
    human_study_count = peptide['human_study_count'] or 0

    cur.execute(
        "SELECT report_count, serious_count, has_black_box_warning, has_active_recall FROM fda_events WHERE peptide_id = %s",
        (peptide_id,),
    )
    fda = cur.fetchone()
    ae_count = fda['report_count'] if fda else 0
    serious_ae_count = fda['serious_count'] if fda else 0
    has_black_box = fda['has_black_box_warning'] if fda else False
    has_active_recall = fda['has_active_recall'] if fda else False

    if is_fda:
        score = 70.0
        score += 15  # FDA-approved bonus

        if ae_count < 1000:
            score += 10
        elif ae_count > 50000:
            score -= 15
        elif ae_count > 10000:
            score -= 5

        if serious_ae_count > 10000:
            score -= 20
        elif serious_ae_count > 1000:
            score -= 10

        if has_black_box:
            score -= 25
        if has_active_recall:
            score -= 30
    else:
        score = 50.0

        cur.execute(
            "SELECT COUNT(*) AS cnt FROM clinical_trials WHERE peptide_id = %s",
            (peptide_id,),
        )
        trial_count = cur.fetchone()['cnt']

        animal_study_count = peptide.get('animal_study_count', 0) or 0
        cur.execute("SELECT animal_study_count FROM peptides WHERE id = %s", (peptide_id,))
        p2 = cur.fetchone()
        if p2:
            animal_study_count = p2['animal_study_count'] or 0

        if human_study_count > 0:
            score += 15
        if animal_study_count > 5:
            score += 10
        if ae_count < 50:
            score += 15
        if is_cat2:
            score -= 15
        if paper_count < 5 and trial_count == 0:
            score -= 10

    return max(0.0, min(score, 100.0))


def compute_peptide_evidence_level(peptide_id: int, cur) -> str:
    cur.execute(
        "SELECT is_fda_approved, paper_count FROM peptides WHERE id = %s",
        (peptide_id,),
    )
    peptide = cur.fetchone()

    if peptide['is_fda_approved']:
        return 'fda_approved'

    cur.execute(
        """
        SELECT phase, status FROM clinical_trials WHERE peptide_id = %s
        """,
        (peptide_id,),
    )
    trials = cur.fetchall()

    phase3_with_results = any(
        t['phase'] and '3' in str(t['phase'])
        and t['status'] and 'completed' in str(t['status']).lower()
        for t in trials
    )
    if phase3_with_results:
        return 'strong_clinical_evidence'

    paper_count = peptide['paper_count'] or 0
    if trials or paper_count > 20:
        return 'emerging_research'

    if paper_count >= 5:
        return 'preclinical_only'

    return 'insufficient_data'


# ─── VENDOR SCORING ──────────────────────────────────────────────────────────

def compute_vendor_transparency_score(vendor: dict) -> float:
    score = 10.0  # baseline
    if vendor.get('coa_available'):
        score += 30
    if vendor.get('hplc_testing'):
        score += 20
    if vendor.get('third_party_lab'):
        score += 25
    if vendor.get('batch_tracking'):
        score += 15
    return min(score, 100.0)


def compute_vendor_reputation_score(vendor: dict, cur) -> float:
    vendor_id = vendor['id']
    cur.execute(
        """
        SELECT source, rating, review_count
        FROM vendor_reputation WHERE vendor_id = %s
        """,
        (vendor_id,),
    )
    reps = cur.fetchall()

    ratings = [float(r['rating']) for r in reps if r['rating'] is not None]
    avg_rating = (sum(ratings) / len(ratings)) if ratings else 0.0

    years = vendor.get('years_in_business') or 0

    score = 15.0  # neutral Reddit baseline
    score += min(avg_rating * 8, 40)
    score += min(years * 5, 20)

    return min(score, 100.0)


def compute_vendor_compliance_score(vendor: dict, cur) -> float:
    vendor_id = vendor['id']

    cur.execute(
        "SELECT COUNT(*) AS cnt FROM fda_warnings WHERE entity_type = 'vendor' AND entity_id = %s",
        (vendor_id,),
    )
    warning_count = cur.fetchone()['cnt']

    payment_methods = vendor.get('payment_methods') or []
    if isinstance(payment_methods, str):
        payment_methods = [payment_methods]

    crypto_only = payment_methods and all(
        m in ('bitcoin', 'ethereum', 'crypto') for m in payment_methods
    )
    has_credit_card = 'credit_card' in payment_methods

    score = 0.0
    if warning_count == 0:
        score += 40
    if vendor.get('proper_disclaimers'):
        score += 20
    if vendor.get('no_health_claims'):
        score += 20
    if has_credit_card:
        score += 10
    if crypto_only:
        score -= 10
    if warning_count > 0:
        score -= 40

    return max(0.0, min(score, 100.0))


# ─── MAIN ────────────────────────────────────────────────────────────────────

def run():
    conn = get_connection()
    cur = get_cursor(conn)

    # ── Peptides ──────────────────────────────────────────────────────────────
    cur.execute("SELECT id, name, classification FROM peptides")
    peptides = cur.fetchall()

    print(f"\n{'='*60}")
    print(f"PEPTIDE TRUST SCORES ({len(peptides)} peptides)")
    print(f"{'='*60}")

    for peptide in peptides:
        pid = peptide['id']
        name = peptide['name']

        research_score = compute_peptide_research_score(pid, cur)
        safety_score = compute_peptide_safety_score(pid, cur)
        trust_score = research_score * 0.5 + safety_score * 0.5
        trust_grade = score_to_grade(trust_score)
        evidence_level = compute_peptide_evidence_level(pid, cur)

        cur.execute(
            """
            UPDATE peptides
            SET trust_score = %s,
                trust_grade = %s,
                research_score = %s,
                safety_score = %s,
                evidence_level = %s
            WHERE id = %s
            """,
            (trust_score, trust_grade, research_score, safety_score,
             evidence_level, pid),
        )

        print(
            f"  {name:<30} "
            f"trust={trust_score:5.1f} ({trust_grade:<3}) "
            f"research={research_score:5.1f}  safety={safety_score:5.1f}  "
            f"evidence={evidence_level}"
        )

    conn.commit()

    # ── Vendors ───────────────────────────────────────────────────────────────
    cur.execute(
        """
        SELECT id, name, coa_available, hplc_testing, third_party_lab,
               batch_tracking, years_in_business, payment_methods,
               proper_disclaimers, no_health_claims
        FROM vendors
        """
    )
    vendors = cur.fetchall()

    print(f"\n{'='*60}")
    print(f"VENDOR TRUST SCORES ({len(vendors)} vendors)")
    print(f"{'='*60}")

    for vendor in vendors:
        vid = vendor['id']
        name = vendor['name']

        transparency = compute_vendor_transparency_score(vendor)
        reputation = compute_vendor_reputation_score(vendor, cur)
        compliance = compute_vendor_compliance_score(vendor, cur)

        trust_score = transparency * 0.40 + reputation * 0.35 + compliance * 0.25
        trust_grade = score_to_grade(trust_score)

        cur.execute(
            """
            UPDATE vendors
            SET trust_score = %s,
                trust_grade = %s,
                transparency_score = %s,
                reputation_score = %s,
                compliance_score = %s
            WHERE id = %s
            """,
            (trust_score, trust_grade, transparency, reputation,
             compliance, vid),
        )

        print(
            f"  {name:<30} "
            f"trust={trust_score:5.1f} ({trust_grade:<3}) "
            f"transp={transparency:5.1f}  rep={reputation:5.1f}  "
            f"comply={compliance:5.1f}"
        )

    conn.commit()
    cur.close()
    conn.close()
    print(f"\nDone.\n")


if __name__ == '__main__':
    run()
