import pg from 'pg';
import { resolve4 } from 'node:dns/promises';

let pool: pg.Pool | null = null;
let resolvedConnStr: string | null = null;

async function getResolvedConnectionString(): Promise<string> {
  if (resolvedConnStr) return resolvedConnStr;
  const raw = process.env.SUPABASE_URL || import.meta.env.SUPABASE_URL || '';
  try {
    const url = new URL(raw);
    const addresses = await resolve4(url.hostname);
    if (addresses.length > 0) url.hostname = addresses[0];
    resolvedConnStr = url.toString();
  } catch {
    resolvedConnStr = raw;
  }
  return resolvedConnStr;
}

function createPool(connStr: string): pg.Pool {
  const p = new pg.Pool({
    connectionString: connStr,
    ssl: { rejectUnauthorized: false },
    max: 5,
    idleTimeoutMillis: 60_000,
    connectionTimeoutMillis: 15_000,
  });
  p.on('error', () => { pool = null; });
  return p;
}

async function getPool(): Promise<pg.Pool> {
  if (!pool) {
    const connStr = await getResolvedConnectionString();
    pool = createPool(connStr);
  }
  return pool;
}

async function queryWithRetry<T = any>(text: string, params?: any[], retries = 3): Promise<T[]> {
  for (let attempt = 1; attempt <= retries; attempt++) {
    try {
      const p = await getPool();
      const result = await p.query(text, params);
      return result.rows as T[];
    } catch (err: any) {
      const isConnectionError = err.code === 'ECONNRESET' || err.code === 'EPIPE' ||
        err.code === 'ENETUNREACH' || err.code === '57P01' ||
        err.message?.includes('Connection terminated') || err.message?.includes('timeout');
      if (isConnectionError && attempt < retries) {
        pool = null;
        await new Promise(r => setTimeout(r, 1000 * attempt));
        continue;
      }
      throw err;
    }
  }
  return [];
}

// Peptide queries
export async function getAllPeptides() {
  return queryWithRetry('SELECT * FROM peptides ORDER BY trust_score DESC NULLS LAST');
}

export async function getPeptideBySlug(slug: string) {
  const rows = await queryWithRetry('SELECT * FROM peptides WHERE slug = $1', [slug]);
  return rows[0] || null;
}

export async function getTrialsForPeptide(peptideId: number) {
  return queryWithRetry('SELECT * FROM clinical_trials WHERE peptide_id = $1 ORDER BY phase DESC, start_date DESC', [peptideId]);
}

export async function getPapersForPeptide(peptideId: number) {
  return queryWithRetry('SELECT * FROM research_papers WHERE peptide_id = $1 ORDER BY citation_count DESC LIMIT 20', [peptideId]);
}

export async function getFdaEventsForPeptide(peptideId: number) {
  const rows = await queryWithRetry('SELECT * FROM fda_events WHERE peptide_id = $1', [peptideId]);
  return rows[0] || null;
}

export async function getRelatedPeptides(peptideId: number, useCases: string[]) {
  if (!useCases || useCases.length === 0) return [];
  return queryWithRetry(
    `SELECT DISTINCT p.* FROM peptides p
     JOIN peptide_use_cases puc ON p.id = puc.peptide_id
     JOIN use_cases uc ON puc.use_case_id = uc.id
     WHERE uc.slug = ANY($1) AND p.id != $2
     ORDER BY p.trust_score DESC NULLS LAST LIMIT 6`,
    [useCases, peptideId]
  );
}

// Clinic queries
export async function getAllClinics() {
  return queryWithRetry(
    `SELECT cl.*, ci.name as city_name, ci.slug as city_slug,
            s.name as state_name, s.abbreviation as state_abbreviation, s.slug as state_slug
     FROM clinics cl
     LEFT JOIN cities ci ON cl.city_id = ci.id
     LEFT JOIN states s ON cl.state_id = s.id
     ORDER BY cl.google_rating DESC NULLS LAST`
  );
}

export async function getClinicBySlug(slug: string) {
  const rows = await queryWithRetry(
    `SELECT cl.*, ci.name as city_name, ci.slug as city_slug,
            s.name as state_name, s.abbreviation as state_abbreviation, s.slug as state_slug
     FROM clinics cl
     LEFT JOIN cities ci ON cl.city_id = ci.id
     LEFT JOIN states s ON cl.state_id = s.id
     WHERE cl.slug = $1`, [slug]
  );
  return rows[0] || null;
}

export async function getClinicsByCity(cityId: number) {
  return queryWithRetry(
    `SELECT cl.*, ci.name as city_name, s.name as state_name, s.abbreviation as state_abbreviation
     FROM clinics cl
     LEFT JOIN cities ci ON cl.city_id = ci.id
     LEFT JOIN states s ON cl.state_id = s.id
     WHERE cl.city_id = $1
     ORDER BY cl.google_rating DESC NULLS LAST`, [cityId]
  );
}

// Geo queries
export async function getAllStates() {
  return queryWithRetry('SELECT * FROM states WHERE clinic_count > 0 ORDER BY name');
}

export async function getStateBySlug(slug: string) {
  const rows = await queryWithRetry('SELECT * FROM states WHERE slug = $1', [slug]);
  return rows[0] || null;
}

export async function getCitiesByState(stateId: number) {
  return queryWithRetry('SELECT * FROM cities WHERE state_id = $1 AND clinic_count > 0 ORDER BY name', [stateId]);
}

export async function getCityBySlug(slug: string) {
  const rows = await queryWithRetry(
    `SELECT ci.*, s.name as state_name, s.abbreviation as state_abbreviation, s.slug as state_slug
     FROM cities ci
     LEFT JOIN states s ON ci.state_id = s.id
     WHERE ci.slug = $1`, [slug]
  );
  return rows[0] || null;
}

// Vendor queries
export async function getAllVendors() {
  return queryWithRetry('SELECT * FROM vendors ORDER BY trust_score DESC NULLS LAST');
}

export async function getAllVendorsWithTier() {
  return queryWithRetry(
    `SELECT * FROM vendors
     ORDER BY
       CASE WHEN operational_status = 'live' THEN 0 ELSE 1 END,
       COALESCE(affiliate_tier, 2) ASC,
       trust_score DESC NULLS LAST`
  );
}

// Every peptide gets linked from a large share of clinic pages to create a
// full clinic → peptide internal link graph. Previously only 12 peptides
// were featured, leaving the other 24 orphaned — Google never indexed them.
// The clinic page rotates a subset of this list per clinic so the link
// graph stays diverse across the site (see pages/clinic/[slug].astro).
export async function getAllFeaturedPeptides() {
  return queryWithRetry(
    `SELECT id, slug, name, trust_score, common_use_cases
       FROM peptides
      ORDER BY trust_score DESC NULLS LAST`
  );
}

export async function getVendorBySlug(slug: string) {
  const rows = await queryWithRetry('SELECT * FROM vendors WHERE slug = $1', [slug]);
  return rows[0] || null;
}

export async function getTier1Partners() {
  return queryWithRetry(
    `SELECT * FROM vendors
     WHERE affiliate_tier = 1
       AND affiliate_url IS NOT NULL
       AND affiliate_url NOT LIKE '%REPLACE_ME%'
       AND (operational_status IS NULL OR operational_status = 'live')
     ORDER BY trust_score DESC NULLS LAST`
  );
}

export async function getReputationForVendor(vendorId: number) {
  return queryWithRetry('SELECT * FROM vendor_reputation WHERE vendor_id = $1 ORDER BY scraped_at DESC', [vendorId]);
}

export async function getProductsForVendor(vendorId: number, limit = 12) {
  return queryWithRetry(
    `SELECT * FROM vendor_products
     WHERE vendor_id = $1 AND in_stock = TRUE
     ORDER BY price_usd ASC NULLS LAST
     LIMIT $2`,
    [vendorId, limit]
  );
}

// Use case queries
export async function getUseCases() {
  return queryWithRetry('SELECT * FROM use_cases ORDER BY name');
}

export async function getUseCaseBySlug(slug: string) {
  const rows = await queryWithRetry('SELECT * FROM use_cases WHERE slug = $1', [slug]);
  return rows[0] || null;
}

export async function getPeptidesForUseCase(useCaseId: number) {
  return queryWithRetry(
    `SELECT p.* FROM peptides p
     JOIN peptide_use_cases puc ON p.id = puc.peptide_id
     WHERE puc.use_case_id = $1
     ORDER BY puc.relevance_rank, p.trust_score DESC NULLS LAST`,
    [useCaseId]
  );
}

// Comparison queries
export async function getAllComparisons() {
  return queryWithRetry(
    `SELECT c.*, pa.name as peptide_a_name, pa.slug as peptide_a_slug,
            pb.name as peptide_b_name, pb.slug as peptide_b_slug
     FROM comparisons c
     JOIN peptides pa ON c.peptide_a_id = pa.id
     JOIN peptides pb ON c.peptide_b_id = pb.id
     ORDER BY c.slug`
  );
}

export async function getComparisonBySlug(slug: string) {
  const rows = await queryWithRetry(
    `SELECT c.*, pa.name as peptide_a_name, pa.slug as peptide_a_slug,
            pb.name as peptide_b_name, pb.slug as peptide_b_slug
     FROM comparisons c
     JOIN peptides pa ON c.peptide_a_id = pa.id
     JOIN peptides pb ON c.peptide_b_id = pb.id
     WHERE c.slug = $1`, [slug]
  );
  return rows[0] || null;
}

// Change log
export async function getChangeLog(limit = 50) {
  return queryWithRetry('SELECT * FROM change_log ORDER BY detected_at DESC LIMIT $1', [limit]);
}
