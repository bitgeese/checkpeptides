# CheckPeptides

"Carfax for Peptides" — consumer trust verification directory for peptides.

**Domain:** checkpeptides.com
**Spec (Phase 1):** `../../docs/superpowers/specs/2026-04-07-checkpeptides-design.md`
**Plan (Phase 1):** `../../docs/superpowers/plans/2026-04-07-checkpeptides-phase1.md`
**Spec (Phase 2):** `../../docs/superpowers/specs/2026-04-10-checkpeptides-vendor-affiliate-design.md`
**Plan (Phase 2):** `../../docs/superpowers/plans/2026-04-10-checkpeptides-vendor-affiliate.md`

## Tech Stack

- **Frontend:** Astro 6 (SSG) + Tailwind CSS v4 + IBM Plex Sans/Mono + DM Serif Display
- **Database:** PostgreSQL (Supabase free tier)
- **Data Pipeline:** Python ETL + Modal (`checkpeptides-enrich` app)
- **Hosting:** Cloudflare Pages
- **Analytics:** Plausible
- **Cost:** ~$5-15/mo

## Status

**Phase 1:** Site live at checkpeptides.com (deployed 2026-04-08). 36 peptides, 7,836 clinics, 15 vendors, 10 comparisons, 15 use cases.

**Phase 2 (vendor enrichment + two-tier affiliate):** ~95% complete.
- DB migration 002 applied to production
- Modal app `checkpeptides-enrich` deployed with 4 functions
- 15 vendors enriched with operational status, COA/shipping/pricing/lab data
- 4 tier-1 affiliate partners seeded (REPLACE_ME ref codes pending signup approval)
- 3 dead vendors (Peptide Sciences, Amino Asylum, American Peptide) marked with operational banner
- Dossier-style UI: spec-sheet vendor pages, gold-accented affiliate CTAs, editorial disclosure

## Pending manual actions (user)

1. Apply to the 4 affiliate programs:
   - Swiss Chems — https://swisschems.is/affiliate-program/
   - Behemoth Labz — https://behemothlabz.com/affiliate-area/
   - Limitless Life Nootropics — https://limitlesslifenootropics.com/affiliates/
   - Sports Technology Labs — https://sportstechnologylabs.com/affiliate-registration/
2. After approval, replace `REPLACE_ME` in `pipeline/vendors-affiliate.yml` with real ref codes, then run `modal run pipeline/modal_enrich.py::load_affiliate_config`
3. Redeploy site: `cd site && npm run build && npx wrangler pages deploy dist --project-name=checkpeptides`
4. Manual CJ + Awin sweep: log into each publisher dashboard, search the 15 vendor names, and note any matches (expected yield is low but worth the 10min pass)

## Build

Local build takes ~39 min (8007 pages, dominated by 7,836 clinic SSG pages). Must pass `SUPABASE_URL` explicitly:

```bash
cd projects/checkpeptides && set -a && . ./.env && set +a && cd site && SUPABASE_URL="$SUPABASE_URL" npm run build
npx wrangler pages deploy site/dist --project-name=checkpeptides
```

## Modal (Background Jobs)

**App:** `checkpeptides-enrich` — https://modal.com/apps/maciek-61303/main/deployed/checkpeptides-enrich

**Secrets:** `supabase-cp` (DB URL), `telegram-checkpeptides` (bot token + chat_id), `plausible-monitor` (reused from supplementchecker)

**Telegram bot:** `@checkpeptides_monitor_bot`

### Functions

| Function | Schedule | What |
|---|---|---|
| `enrich_vendor` | on-demand | Per-vendor parallel enrichment (max 15 containers, 300s, 2 retries). Skips vendors with `shut_down_verified_at` set — curator YAML wins over runtime detection. |
| `load_affiliate_config` | on-demand | Reads `pipeline/vendors-affiliate.yml` and upserts into vendors table. Run after editing the YAML. |
| `weekly_monitor` | `0 8 * * 1` (Mon 8am UTC) | Plausible v2 API pull of `Outbound: Vendor Affiliate` + `Outbound: Vendor Direct` events → Telegram digest. |
| `monthly_vendor_refresh` | on-demand | Re-run `enrich_vendor` for all vendors, post diff digest to Telegram. Not scheduled — *Modal Starter plan caps scheduled functions at 5 across the account (confirmed by deploy error 2026-04-11). Account currently runs 5 crons total (SC 4 + CP 1). Adding more requires dropping one or moving to HTTP-trigger hybrid like niejedzie.pl — see `projects/pkp-delay-tracker/niejedzie/pipeline/`.* |

### Manual commands

```bash
cd pipeline
set -a && . ../.env && set +a   # SUPABASE_URL for local_entrypoint

# Parallel enrichment of all 15 vendors (~1 min)
modal run modal_enrich.py::enrich_all

# Single vendor enrichment (smoke test)
modal run modal_enrich.py::enrich_single --slug swiss-chems

# Load hand-curated YAML into DB (run after editing vendors-affiliate.yml)
modal run modal_enrich.py::load_affiliate_config

# Trigger weekly report manually (otherwise runs Mon 8am UTC)
modal run modal_enrich.py::weekly_monitor

# Trigger monthly refresh manually
modal run modal_enrich.py::monthly_vendor_refresh

# Redeploy after code changes
modal deploy modal_enrich.py
```

## Python helpers

- `pipeline/vendor_enrich_helpers.py` — pure-function helpers (liveness detection, COA / shipping / pricing / lab extraction), 17 passing pytest tests
- `pipeline/test_vendor_enrich_helpers.py` — unit tests, run via `python3 -m pytest pipeline/test_vendor_enrich_helpers.py -v`
- `pipeline/vendors-affiliate.yml` — hand-curated affiliate source of truth (14 entries). Tier-1 vendors have `REPLACE_ME` placeholders in affiliate_url — replace after signup, then re-run `load_affiliate_config`.

## Frontend architecture (vendor components)

- `site/src/lib/affiliate-links.ts` — `getVendorCTA(vendor)` decides tier-1 vs tier-2 rendering
- `site/src/components/VendorCTA.astro` — tier-1 = gold-accented card + sponsored micro-label, tier-2 = citation-style text link
- `site/src/components/OperationalStatusBanner.astro` — amber erratum notice for non-live vendors
- `site/src/components/VerifiedDetails.astro` — spec-sheet sidebar card (COA, lab, shipping, price) in IBM Plex Mono
- `site/src/components/AffiliateProgramCard.astro` — editorial disclosure block for tier-1 vendors
- `site/src/pages/affiliate-disclosure.astro` — dossier-style FTC disclosure with numbered sections
