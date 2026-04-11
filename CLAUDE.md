# CheckPeptides

"Carfax for Peptides" — consumer trust verification directory for peptides.

**Domain:** checkpeptides.com
**Spec:** `../../docs/superpowers/specs/2026-04-07-checkpeptides-design.md`
**Plan:** `../../docs/superpowers/plans/2026-04-07-checkpeptides-phase1.md`

## Tech Stack

- **Frontend:** Astro 6 (SSG) + Tailwind CSS v4
- **Database:** PostgreSQL (Supabase free tier)
- **Data Pipeline:** Python ETL + GitHub Actions
- **Hosting:** Cloudflare Pages
- **Analytics:** Plausible
- **Cost:** ~$5-15/mo

## Status

Phase 1 ~90% complete. Site live at checkpeptides.com (8,016 pages deployed 2026-04-08).

**Data:** 36 peptides, 7,836 clinics, 15 vendors, 10 comparisons, 15 use cases.

**Next:** Expand city coverage (61→200+), monitoring cron jobs, GSC/IndexNow, Plausible analytics.

## Traffic state (2026-04-10)

~48 hours after deploy. Still in the indexing wait.

- **GSC (28d):** 0 clicks / **33 impressions.** First impressions all on Apr 8. Indexing wave starting.
- **Plausible (30d):** **16 visitors / 18 pageviews / 94% bounce / 4s duration.** Brand new, all bounce.
- **Top Plausible page:** `/` (11 v / 12 pv). Direct traffic only.
- **Top GSC queries:** "ivita wellness reviews" (3 impr / pos 7.7), "regenerative medicine la reviews" (3 impr / pos 10.3), "4ever young hoboken reviews" (1 impr / pos 8.0). Clinic-review intent already landing at top positions.
- **Interesting:** "acupuncture near me" at pos 1.0 with 1 impression — weird but suggests CheckPeptides pages are getting indexed for adjacent wellness queries. Monitor for scope drift.
- **Read:** Too early to judge. Don't touch. Recheck around Apr 24 (2 weeks post-launch). Focus next session on GSC/IndexNow setup + monitoring crons.

## Build

Local build takes ~70 min (7,836 clinic SSG pages). Must pass `SUPABASE_URL` explicitly:

```bash
cd projects/checkpeptides && source .env && cd site && SUPABASE_URL="$SUPABASE_URL" npm run build
npx wrangler pages deploy site/dist --project-name=checkpeptides
```
