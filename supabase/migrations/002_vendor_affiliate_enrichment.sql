-- 002_vendor_affiliate_enrichment.sql
-- Adds affiliate tiering, operational status, and enrichment fields to vendors.

ALTER TABLE vendors
    ADD COLUMN affiliate_tier           INTEGER DEFAULT 2,
    ADD COLUMN program_type             TEXT,
    ADD COLUMN affiliate_url            TEXT,
    ADD COLUMN commission_rate          TEXT,
    ADD COLUMN commission_notes         TEXT,
    ADD COLUMN signup_url               TEXT,
    ADD COLUMN operational_status       TEXT DEFAULT 'live',
    ADD COLUMN shut_down_reason         TEXT,
    ADD COLUMN shut_down_verified_at    DATE,
    ADD COLUMN coa_url                  TEXT,
    ADD COLUMN coa_pdf_count            INTEGER DEFAULT 0,
    ADD COLUMN shipping_countries       TEXT[],
    ADD COLUMN shipping_policy_url      TEXT,
    ADD COLUMN price_range_min_usd      NUMERIC,
    ADD COLUMN price_range_max_usd      NUMERIC,
    ADD COLUMN lab_partner              TEXT,
    ADD COLUMN last_enriched_at         TIMESTAMPTZ;

ALTER TABLE vendors ADD CONSTRAINT vendors_operational_status_check
    CHECK (operational_status IN ('live', 'shut_down', 'for_sale', 'rebranded', 'login_gated', 'unknown'));

ALTER TABLE vendors ADD CONSTRAINT vendors_affiliate_tier_check
    CHECK (affiliate_tier IN (1, 2));

CREATE INDEX idx_vendors_affiliate_tier_live
    ON vendors(affiliate_tier, trust_score DESC NULLS LAST)
    WHERE operational_status = 'live';

CREATE TABLE vendor_research_log (
    id              SERIAL PRIMARY KEY,
    vendor_id       INTEGER REFERENCES vendors(id) ON DELETE CASCADE,
    run_at          TIMESTAMPTZ DEFAULT NOW(),
    field_changed   TEXT NOT NULL,
    old_value       TEXT,
    new_value       TEXT,
    detected_by     TEXT NOT NULL
);

CREATE INDEX idx_vendor_research_log_vendor_run ON vendor_research_log(vendor_id, run_at DESC);
CREATE INDEX idx_vendor_research_log_run_at ON vendor_research_log(run_at DESC);
