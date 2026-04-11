"""Seed peptides and use_cases tables from config, enriched with PubChem data."""
import json
import time
import requests

from db import get_connection, get_cursor
from config import PEPTIDE_SEEDS, USE_CASES, PUBCHEM_BASE, slugify


def fetch_pubchem(search_term):
    """Fetch chemical properties from PubChem. Returns dict or None."""
    url = f"{PUBCHEM_BASE}/compound/name/{requests.utils.quote(search_term)}/JSON"
    try:
        resp = requests.get(url, timeout=15)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
        props = data.get('PC_Compounds', [{}])[0]

        formula = None
        mol_weight = None
        cid = None

        # CID
        cid_list = props.get('id', {}).get('id', {}).get('cid')
        if cid_list is not None:
            cid = cid_list

        # Props array
        for prop in props.get('props', []):
            urn = prop.get('urn', {})
            label = urn.get('label', '')
            name = urn.get('name', '')
            val = prop.get('value', {})

            if label == 'Molecular Formula':
                formula = val.get('sval')
            elif label == 'Molecular Weight':
                mol_weight_str = val.get('sval') or val.get('fval')
                if mol_weight_str is not None:
                    try:
                        mol_weight = float(mol_weight_str)
                    except (ValueError, TypeError):
                        pass

        return {'formula': formula, 'molecular_weight': mol_weight, 'pubchem_cid': cid}
    except Exception as e:
        print(f"  PubChem error for '{search_term}': {e}")
        return None


def seed_use_cases(conn):
    """Insert all USE_CASES into the use_cases table."""
    with get_cursor(conn) as cur:
        for slug, name in USE_CASES:
            cur.execute(
                """
                INSERT INTO use_cases (slug, name)
                VALUES (%s, %s)
                ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name
                """,
                (slug, name),
            )
    conn.commit()
    print(f"Seeded {len(USE_CASES)} use cases.")


def get_use_case_ids(cur, slugs):
    """Return a dict mapping slug → id for the given slugs."""
    if not slugs:
        return {}
    cur.execute(
        "SELECT id, slug FROM use_cases WHERE slug = ANY(%s)",
        (slugs,),
    )
    return {row['slug']: row['id'] for row in cur.fetchall()}


def seed_peptides(conn):
    """Insert peptides and link to use_cases."""
    count = 0
    for (name, aliases, search_term, classification, use_case_slugs, is_fda_approved, is_category_2) in PEPTIDE_SEEDS:
        slug = slugify(name)
        print(f"{name} ({slug})... ", end='', flush=True)

        # Fetch PubChem data
        chem = fetch_pubchem(search_term)
        time.sleep(0.3)

        formula = chem['formula'] if chem else None
        mol_weight = chem['molecular_weight'] if chem else None
        pubchem_cid = chem['pubchem_cid'] if chem else None

        try:
            with get_cursor(conn) as cur:
                cur.execute(
                    """
                    INSERT INTO peptides (
                        slug, name, aliases, formula, molecular_weight, pubchem_cid,
                        classification, is_fda_approved, is_category_2, common_use_cases
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (slug) DO UPDATE SET
                        name             = EXCLUDED.name,
                        aliases          = EXCLUDED.aliases,
                        formula          = EXCLUDED.formula,
                        molecular_weight = EXCLUDED.molecular_weight,
                        pubchem_cid      = EXCLUDED.pubchem_cid,
                        classification   = EXCLUDED.classification,
                        is_fda_approved  = EXCLUDED.is_fda_approved,
                        is_category_2    = EXCLUDED.is_category_2,
                        common_use_cases = EXCLUDED.common_use_cases,
                        updated_at       = NOW()
                    RETURNING id
                    """,
                    (
                        slug, name, aliases, formula, mol_weight, pubchem_cid,
                        classification, is_fda_approved, is_category_2, use_case_slugs,
                    ),
                )
                row = cur.fetchone()
                peptide_id = row['id']

                # Link use_cases
                uc_ids = get_use_case_ids(cur, use_case_slugs)
                for rank, uc_slug in enumerate(use_case_slugs):
                    uc_id = uc_ids.get(uc_slug)
                    if uc_id is None:
                        continue
                    cur.execute(
                        """
                        INSERT INTO peptide_use_cases (peptide_id, use_case_id, relevance_rank)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (peptide_id, use_case_id) DO UPDATE SET relevance_rank = EXCLUDED.relevance_rank
                        """,
                        (peptide_id, uc_id, rank),
                    )

            conn.commit()
            status = f"cid={pubchem_cid}" if pubchem_cid else "no PubChem match"
            print(f"ok ({status})")
            count += 1
        except Exception as e:
            conn.rollback()
            print(f"ERROR: {e}")

    print(f"\nDone. Seeded {count}/{len(PEPTIDE_SEEDS)} peptides.")


def main():
    conn = get_connection()
    try:
        seed_use_cases(conn)
        seed_peptides(conn)
    finally:
        conn.close()


if __name__ == '__main__':
    main()
