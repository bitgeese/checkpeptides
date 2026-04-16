export interface Peptide {
  id: number;
  name: string;
  slug: string;
  aliases: string[] | null;
  description: string | null;
  mechanism: string | null;
  half_life: string | null;
  dosing_notes: string | null;
  legal_status: string | null;
  fda_status: string | null;
  trust_score: number | null;
  trust_label: string | null;
  evidence_summary: string | null;
  primary_use_cases: string[] | null;
  // Deep content fields (added by migration 003)
  llm_analysis: string | null;
  llm_faqs: { question: string; answer: string }[] | null;
  created_at: string;
  updated_at: string;
}

export interface ClinicalTrial {
  id: number;
  peptide_id: number;
  nct_id: string;
  title: string;
  phase: string | null;
  status: string | null;
  conditions: string[] | null;
  interventions: string[] | null;
  start_date: string | null;
  completion_date: string | null;
  enrollment: number | null;
  sponsor: string | null;
  url: string | null;
  created_at: string;
}

export interface ResearchPaper {
  id: number;
  peptide_id: number;
  pubmed_id: string;
  title: string;
  authors: string[] | null;
  journal: string | null;
  publication_date: string | null;
  abstract: string | null;
  citation_count: number | null;
  url: string | null;
  created_at: string;
}

export interface FdaEvent {
  id: number;
  peptide_id: number;
  total_reports: number | null;
  serious_reports: number | null;
  death_reports: number | null;
  hospitalization_reports: number | null;
  most_common_reactions: string[] | null;
  data_year: number | null;
  created_at: string;
  updated_at: string;
}

export interface State {
  id: number;
  name: string;
  abbreviation: string;
  slug: string;
  clinic_count: number;
  created_at: string;
}

export interface City {
  id: number;
  state_id: number;
  name: string;
  slug: string;
  clinic_count: number;
  // joined fields
  state_name?: string;
  state_abbreviation?: string;
  state_slug?: string;
  created_at: string;
}

export interface Clinic {
  id: number;
  name: string;
  slug: string;
  city_id: number | null;
  state_id: number | null;
  address: string | null;
  phone: string | null;
  website: string | null;
  google_rating: number | null;
  google_review_count: number | null;
  peptides_offered: string[] | null;
  services: string[] | null;
  description: string | null;
  verified: boolean;
  created_at: string;
  updated_at: string;
  // joined fields
  city_name?: string;
  city_slug?: string;
  state_name?: string;
  state_abbreviation?: string;
  state_slug?: string;
}

export interface Vendor {
  id: number;
  name: string;
  slug: string;
  website: string | null;
  description: string | null;
  trust_score: number | null;
  trust_label: string | null;
  ships_to: string[] | null;
  peptides_offered: string[] | null;
  third_party_tested: boolean | null;
  coa_available: boolean | null;
  accepts_crypto: boolean | null;
  accepts_credit_card: boolean | null;
  reddit_mentions: number | null;
  reddit_sentiment: string | null;
  created_at: string;
  updated_at: string;
  // Added by migration 002_vendor_affiliate_enrichment.sql
  affiliate_tier: number | null;
  program_type: string | null;
  affiliate_url: string | null;
  commission_rate: string | null;
  commission_notes: string | null;
  signup_url: string | null;
  operational_status: 'live' | 'shut_down' | 'for_sale' | 'rebranded' | 'login_gated' | 'unknown' | null;
  shut_down_reason: string | null;
  shut_down_verified_at: string | null;
  coa_url: string | null;
  coa_pdf_count: number | null;
  shipping_countries: string[] | null;
  shipping_policy_url: string | null;
  price_range_min_usd: number | null;
  price_range_max_usd: number | null;
  lab_partner: string | null;
  last_enriched_at: string | null;
  // Partner-mode merchandising (added by migration 004_vendor_products.sql)
  deal_copy: string | null;
  product_ref_param: string | null;
  trustpilot_rating: number | null;
  trustpilot_count: number | null;
  trustpilot_quote: string | null;
  bbb_rating: string | null;
  bbb_accreditation: boolean | null;
}

export interface VendorProduct {
  id: number;
  vendor_id: number;
  slug: string;
  name: string;
  url: string;
  price_usd: number | null;
  dose_mg: number | null;
  in_stock: boolean;
  raw_category: string | null;
  last_seen_at: string;
  scraper_version: string;
  created_at: string;
}

export interface VendorReputation {
  id: number;
  vendor_id: number;
  source: string;
  content: string | null;
  sentiment: string | null;
  url: string | null;
  scraped_at: string;
}

export interface UseCase {
  id: number;
  name: string;
  slug: string;
  description: string | null;
  created_at: string;
}

export interface PeptideUseCase {
  peptide_id: number;
  use_case_id: number;
  relevance_rank: number | null;
}

export interface Comparison {
  id: number;
  slug: string;
  peptide_a_id: number;
  peptide_b_id: number;
  summary: string | null;
  winner: string | null;
  criteria: Record<string, any> | null;
  created_at: string;
  updated_at: string;
  // joined fields
  peptide_a_name?: string;
  peptide_a_slug?: string;
  peptide_b_name?: string;
  peptide_b_slug?: string;
}

export interface ChangeLogEntry {
  id: number;
  entity_type: string;
  entity_id: number;
  field_changed: string;
  old_value: string | null;
  new_value: string | null;
  detected_at: string;
}
