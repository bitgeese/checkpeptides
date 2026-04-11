"""Modal app for CheckPeptides vendor enrichment.

Functions:
    enrich_vendor        - Per-vendor liveness + COA/shipping/pricing/lab enrichment (parallel)
    load_affiliate_config - Load vendors-affiliate.yml into the vendors table
    weekly_monitor       - Weekly Plausible pull + Telegram summary (scheduled Mon 8am UTC)
    monthly_vendor_refresh - Monthly re-enrich + diff + Telegram digest (scheduled 1st 6am UTC)

Entrypoints:
    enrich_all           - modal run modal_enrich.py::enrich_all
    enrich_single --slug - modal run modal_enrich.py::enrich_single --slug swiss-chems

Deploy:
    modal deploy modal_enrich.py
"""

from __future__ import annotations

import os
import sys
import modal

app = modal.App("checkpeptides-enrich")

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "psycopg2-binary>=2.9",
        "requests>=2.31",
        "beautifulsoup4>=4.12",
        "pyyaml>=6.0",
    )
    .add_local_file(
        local_path="vendor_enrich_helpers.py",
        remote_path="/root/vendor_enrich_helpers.py",
    )
    .add_local_file(
        local_path="vendors-affiliate.yml",
        remote_path="/root/vendors-affiliate.yml",
    )
)

SECRETS = [
    modal.Secret.from_name("supabase-cp"),
    modal.Secret.from_name("telegram-checkpeptides"),
]


def _get_conn():
    import psycopg2
    return psycopg2.connect(os.environ["SUPABASE_URL"])


def _log_change(cur, vendor_id: int, field: str, old_value, new_value, detected_by: str) -> None:
    if str(old_value) == str(new_value):
        return
    cur.execute(
        """INSERT INTO vendor_research_log (vendor_id, field_changed, old_value, new_value, detected_by)
           VALUES (%s, %s, %s, %s, %s)""",
        (vendor_id, field, str(old_value) if old_value is not None else None,
         str(new_value) if new_value is not None else None, detected_by),
    )


# ─── load_affiliate_config ───────────────────────────────────────────────────

@app.function(image=image, secrets=SECRETS, timeout=60)
def load_affiliate_config() -> dict:
    """Load pipeline/vendors-affiliate.yml into the vendors table.

    Returns a summary dict: {'updated': int, 'warnings': [str]}.
    """
    import yaml

    with open("/root/vendors-affiliate.yml") as f:
        config = yaml.safe_load(f)

    allowed_fields = (
        "affiliate_tier", "program_type", "affiliate_url", "commission_rate",
        "commission_notes", "signup_url", "operational_status",
        "shut_down_reason", "shut_down_verified_at",
    )

    warnings: list[str] = []
    updated = 0

    conn = _get_conn()
    try:
        with conn.cursor() as cur:
            for slug, entry in config.items():
                cur.execute("SELECT id FROM vendors WHERE slug = %s", (slug,))
                row = cur.fetchone()
                if not row:
                    warnings.append(f"vendor slug not found in DB: {slug}")
                    continue
                vendor_id = row[0]

                if entry.get("affiliate_tier") == 1:
                    url = entry.get("affiliate_url", "")
                    if "REPLACE_ME" in url:
                        warnings.append(
                            f"{slug}: tier 1 but ref code is REPLACE_ME — tier-2 CTA will render"
                        )

                set_clauses = []
                values = []
                for field, value in entry.items():
                    if field not in allowed_fields:
                        continue
                    set_clauses.append(f"{field} = %s")
                    values.append(value)

                if not set_clauses:
                    continue

                fields_to_track = [f for f in allowed_fields if f in entry]
                cur.execute(
                    f"SELECT {', '.join(fields_to_track)} FROM vendors WHERE id = %s",
                    (vendor_id,),
                )
                old_row = cur.fetchone() or (None,) * len(fields_to_track)
                old_values = dict(zip(fields_to_track, old_row))

                values.append(vendor_id)
                cur.execute(
                    f"UPDATE vendors SET {', '.join(set_clauses)} WHERE id = %s",
                    values,
                )

                for field, new_value in entry.items():
                    if field not in allowed_fields:
                        continue
                    _log_change(cur, vendor_id, field, old_values.get(field), new_value, "load_affiliate_config")

                updated += 1

            conn.commit()
    finally:
        conn.close()

    print(f"Loaded {updated} vendor entries")
    for warning in warnings:
        print(f"WARN: {warning}")
    return {"updated": updated, "warnings": warnings}
