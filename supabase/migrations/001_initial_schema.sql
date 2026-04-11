-- CheckPeptides Initial Schema
-- Run via: psql $DATABASE_URL -f supabase/migrations/001_initial_schema.sql

-- ─── PEPTIDES ───────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS peptides (
    id                      SERIAL PRIMARY KEY,
    slug                    TEXT UNIQUE NOT NULL,
    name                    TEXT NOT NULL,
    aliases                 TEXT[],
    formula                 TEXT,
    molecular_weight        NUMERIC,
    cas_number              TEXT,
    pubchem_cid             INTEGER,
    classification          TEXT,
    description             TEXT,
    mechanism_of_action     TEXT,
    common_use_cases        TEXT[],
    evidence_level          TEXT DEFAULT 'insufficient_data',
    regulatory_status       TEXT DEFAULT 'unregulated',
    is_fda_approved         BOOLEAN DEFAULT FALSE,
    is_category_2           BOOLEAN DEFAULT FALSE,
    trust_score             NUMERIC,
    trust_grade             TEXT,
    research_score          NUMERIC,
    safety_score            NUMERIC,
    trial_count             INTEGER DEFAULT 0,
    paper_count             INTEGER DEFAULT 0,
    human_study_count       INTEGER DEFAULT 0,
    animal_study_count      INTEGER DEFAULT 0,
    fda_adverse_event_count INTEGER DEFAULT 0,
    fda_serious_ae_count    INTEGER DEFAULT 0,
    llm_summary             TEXT,
    llm_analysis            TEXT,
    last_verified_at        TIMESTAMPTZ,
    created_at              TIMESTAMPTZ DEFAULT NOW(),
    updated_at              TIMESTAMPTZ DEFAULT NOW()
);

-- ─── CLINICAL TRIALS ────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS clinical_trials (
    id                  SERIAL PRIMARY KEY,
    peptide_id          INTEGER REFERENCES peptides(id) ON DELETE CASCADE,
    nct_id              TEXT UNIQUE NOT NULL,
    title               TEXT,
    phase               TEXT,
    status              TEXT,
    conditions          JSONB,
    enrollment          INTEGER,
    sponsor             TEXT,
    sponsor_type        TEXT,
    start_date          DATE,
    completion_date     DATE,
    results_available   BOOLEAN DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_clinical_trials_peptide_id ON clinical_trials(peptide_id);
CREATE INDEX IF NOT EXISTS idx_clinical_trials_nct_id ON clinical_trials(nct_id);

-- ─── RESEARCH PAPERS ────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS research_papers (
    id              SERIAL PRIMARY KEY,
    peptide_id      INTEGER REFERENCES peptides(id) ON DELETE CASCADE,
    pmid            TEXT UNIQUE NOT NULL,
    title           TEXT,
    journal         TEXT,
    pub_date        DATE,
    authors         TEXT[],
    citation_count  INTEGER,
    study_type      TEXT DEFAULT 'unknown',
    has_abstract    BOOLEAN DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_research_papers_peptide_id ON research_papers(peptide_id);
CREATE INDEX IF NOT EXISTS idx_research_papers_pmid ON research_papers(pmid);

-- ─── FDA EVENTS ─────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS fda_events (
    id                      SERIAL PRIMARY KEY,
    peptide_id              INTEGER REFERENCES peptides(id) ON DELETE CASCADE UNIQUE,
    report_count            INTEGER DEFAULT 0,
    serious_count           INTEGER DEFAULT 0,
    common_reactions        JSONB,
    has_drug_label          BOOLEAN DEFAULT FALSE,
    has_black_box_warning   BOOLEAN DEFAULT FALSE,
    has_active_recall       BOOLEAN DEFAULT FALSE,
    last_updated            TIMESTAMPTZ DEFAULT NOW()
);

-- ─── FDA WARNINGS ───────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS fda_warnings (
    id              SERIAL PRIMARY KEY,
    entity_type     TEXT NOT NULL,
    entity_id       INTEGER NOT NULL,
    warning_date    DATE,
    description     TEXT,
    url             TEXT
);

CREATE INDEX IF NOT EXISTS idx_fda_warnings_entity ON fda_warnings(entity_type, entity_id);

-- ─── STATES ─────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS states (
    id              SERIAL PRIMARY KEY,
    slug            TEXT UNIQUE NOT NULL,
    name            TEXT NOT NULL,
    abbreviation    TEXT NOT NULL,
    clinic_count    INTEGER DEFAULT 0,
    city_count      INTEGER DEFAULT 0,
    intro_text      TEXT
);

-- ─── CITIES ─────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS cities (
    id                  SERIAL PRIMARY KEY,
    slug                TEXT UNIQUE NOT NULL,
    name                TEXT NOT NULL,
    state_id            INTEGER REFERENCES states(id) ON DELETE CASCADE,
    lat                 NUMERIC(9,6),
    lng                 NUMERIC(9,6),
    clinic_count        INTEGER DEFAULT 0,
    avg_rating          NUMERIC(2,1),
    intro_text          TEXT,
    meta_title          TEXT,
    meta_description    TEXT
);

CREATE INDEX IF NOT EXISTS idx_cities_state_id ON cities(state_id);

-- ─── CLINICS ────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS clinics (
    id                      SERIAL PRIMARY KEY,
    slug                    TEXT UNIQUE NOT NULL,
    name                    TEXT NOT NULL,
    address                 TEXT,
    city_id                 INTEGER REFERENCES cities(id) ON DELETE CASCADE,
    state_id                INTEGER REFERENCES states(id) ON DELETE CASCADE,
    zip                     TEXT,
    lat                     NUMERIC(9,6),
    lng                     NUMERIC(9,6),
    phone                   TEXT,
    website                 TEXT,
    email                   TEXT,
    google_rating           NUMERIC(2,1),
    google_review_count     INTEGER DEFAULT 0,
    npi_number              TEXT,
    npi_verified            BOOLEAN DEFAULT FALSE,
    peptide_society_member  BOOLEAN DEFAULT FALSE,
    services                JSONB,
    pricing_min             NUMERIC,
    pricing_max             NUMERIC,
    hours                   JSONB,
    description             TEXT,
    google_cid              TEXT,
    categories              TEXT[],
    last_verified_at        TIMESTAMPTZ,
    created_at              TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_clinics_city_id ON clinics(city_id);
CREATE INDEX IF NOT EXISTS idx_clinics_state_id ON clinics(state_id);
CREATE INDEX IF NOT EXISTS idx_clinics_slug ON clinics(slug);

-- ─── VENDORS ────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS vendors (
    id                      SERIAL PRIMARY KEY,
    slug                    TEXT UNIQUE NOT NULL,
    name                    TEXT NOT NULL,
    website                 TEXT,
    trust_score             NUMERIC,
    trust_grade             TEXT,
    transparency_score      NUMERIC,
    reputation_score        NUMERIC,
    compliance_score        NUMERIC,
    coa_available           BOOLEAN DEFAULT FALSE,
    hplc_testing            BOOLEAN DEFAULT FALSE,
    third_party_lab         TEXT,
    batch_tracking          BOOLEAN DEFAULT FALSE,
    years_in_business       INTEGER,
    payment_methods         TEXT[],
    ships_to                TEXT[],
    fda_warnings_count      INTEGER DEFAULT 0,
    proper_disclaimers      BOOLEAN DEFAULT FALSE,
    no_health_claims        BOOLEAN DEFAULT FALSE,
    description             TEXT,
    llm_summary             TEXT,
    last_verified_at        TIMESTAMPTZ,
    created_at              TIMESTAMPTZ DEFAULT NOW()
);

-- ─── VENDOR REPUTATION ──────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS vendor_reputation (
    id              SERIAL PRIMARY KEY,
    vendor_id       INTEGER REFERENCES vendors(id) ON DELETE CASCADE,
    source          TEXT NOT NULL,
    rating          NUMERIC(2,1),
    review_count    INTEGER DEFAULT 0,
    url             TEXT,
    scraped_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_vendor_reputation_vendor_id ON vendor_reputation(vendor_id);

-- ─── COMPARISONS ────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS comparisons (
    id              SERIAL PRIMARY KEY,
    slug            TEXT UNIQUE NOT NULL,
    peptide_a_id    INTEGER REFERENCES peptides(id) ON DELETE CASCADE,
    peptide_b_id    INTEGER REFERENCES peptides(id) ON DELETE CASCADE,
    llm_comparison  TEXT,
    last_updated    TIMESTAMPTZ DEFAULT NOW()
);

-- ─── USE CASES ──────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS use_cases (
    id                  SERIAL PRIMARY KEY,
    slug                TEXT UNIQUE NOT NULL,
    name                TEXT NOT NULL,
    description         TEXT,
    meta_title          TEXT,
    meta_description    TEXT,
    intro_text          TEXT
);

-- ─── PEPTIDE USE CASES (JOIN TABLE) ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS peptide_use_cases (
    peptide_id      INTEGER REFERENCES peptides(id) ON DELETE CASCADE,
    use_case_id     INTEGER REFERENCES use_cases(id) ON DELETE CASCADE,
    relevance_rank  INTEGER DEFAULT 0,
    PRIMARY KEY (peptide_id, use_case_id)
);

-- ─── CHANGE LOG ─────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS change_log (
    id              SERIAL PRIMARY KEY,
    entity_type     TEXT NOT NULL,
    entity_slug     TEXT NOT NULL,
    change_type     TEXT NOT NULL,
    details         JSONB,
    detected_at     TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_change_log_detected_at ON change_log(detected_at DESC);
CREATE INDEX IF NOT EXISTS idx_change_log_entity ON change_log(entity_type, entity_slug);
