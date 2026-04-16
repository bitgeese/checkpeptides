-- 004_vendor_products.sql
-- Adds vendor_products table for partner-mode merchandising
-- and adds marketing/reputation columns to vendors for tier-1 partner pages.

BEGIN;

-- Table: vendor_products
CREATE TABLE vendor_products (
    id              BIGSERIAL PRIMARY KEY,
    vendor_id       BIGINT NOT NULL REFERENCES vendors(id) ON DELETE CASCADE,
    slug            TEXT NOT NULL,
    name            TEXT NOT NULL,
    url             TEXT NOT NULL,
    price_usd       NUMERIC(10, 2),
    dose_mg         NUMERIC(10, 2),
    in_stock        BOOLEAN NOT NULL DEFAULT TRUE,
    raw_category    TEXT,
    last_seen_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    scraper_version TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (vendor_id, slug)
);

CREATE INDEX idx_vendor_products_live
    ON vendor_products (vendor_id, in_stock DESC, price_usd ASC);

-- New vendors columns for partner-mode UI
ALTER TABLE vendors
    ADD COLUMN deal_copy            TEXT,
    ADD COLUMN product_ref_param    TEXT,
    ADD COLUMN trustpilot_rating    NUMERIC(3, 2),
    ADD COLUMN trustpilot_count     INTEGER,
    ADD COLUMN trustpilot_quote     TEXT,
    ADD COLUMN bbb_rating           TEXT,
    ADD COLUMN bbb_accreditation    BOOLEAN;

COMMIT;
