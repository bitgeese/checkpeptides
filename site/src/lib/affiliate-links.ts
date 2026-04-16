import type { Vendor } from './types';

export interface VendorCTAData {
  tier: 1 | 2;
  href: string;
  label: string;
  program: string;
  trackEvent: string;
  showCta: boolean;
  rel: string;
}

/**
 * Decides how to render the primary CTA for a vendor.
 *
 * Tier 1 = monetized affiliate link (gold accent, sponsored+nofollow rel, Affiliate event).
 * Tier 2 = plain visit link (underlined text link, noopener rel, Direct event).
 * showCta=false = don't render any CTA (non-live vendors).
 */
export function getVendorCTA(vendor: Vendor): VendorCTAData {
  if (vendor.operational_status && vendor.operational_status !== 'live') {
    return { tier: 2, href: '', label: '', program: 'none', trackEvent: '', showCta: false, rel: '' };
  }

  const hasRealRefCode =
    vendor.affiliate_url != null && !vendor.affiliate_url.includes('REPLACE_ME');

  if (vendor.affiliate_tier === 1 && hasRealRefCode && vendor.affiliate_url) {
    return {
      tier: 1,
      href: vendor.affiliate_url,
      label: `Shop at ${vendor.name}`,
      program: vendor.slug,
      trackEvent: 'Outbound: Vendor Affiliate',
      showCta: true,
      rel: 'sponsored nofollow noopener',
    };
  }

  return {
    tier: 2,
    href: vendor.website ?? '',
    label: 'Visit Website',
    program: 'direct',
    trackEvent: 'Outbound: Vendor Direct',
    showCta: !!vendor.website,
    rel: 'noopener noreferrer',
  };
}

/**
 * Append an affiliate ref param to a clean product URL.
 *
 * Scraped product URLs are stored clean in vendor_products — the ref param
 * lives on the vendor row (`product_ref_param`) so changing ref codes doesn't
 * require rescraping. Handles URLs that already carry query params by joining
 * with `&` instead of `?`.
 */
export function productAffiliateUrl(productUrl: string, refParam: string | null): string {
  if (!refParam) return productUrl;
  const paramBody = refParam.startsWith('?') ? refParam.slice(1) : refParam;
  const sep = productUrl.includes('?') ? '&' : '?';
  return `${productUrl}${sep}${paramBody}`;
}
