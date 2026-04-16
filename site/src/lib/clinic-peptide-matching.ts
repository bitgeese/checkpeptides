// Clinic → peptide contextual matcher. Used by pages/clinic/[slug].astro to
// build the internal link graph from clinic pages to peptide hub pages.
//
// Matching priorities (highest first):
//   1. Direct peptide name / brand mention in clinic name or description.
//      e.g. description contains "semaglutide" → semaglutide gets priority slot.
//   2. Theme keyword in clinic name or description mapped to peptide
//      common_use_cases. e.g. "weight loss" → peptides tagged weight-loss.
//   3. Rotated fill so niche peptides that rarely match themes still get
//      inbound links for the crawl graph.

export interface MinimalPeptide {
  id: number;
  slug: string;
  name: string;
  trust_score: number | null;
  common_use_cases: string[] | null;
}

export interface MatchedPeptide extends MinimalPeptide {
  reason: 'mentioned' | 'theme' | 'fill';
}

// Substrings searched against lowercased clinic text. First match wins per
// peptide. Order brand names before generic so brand hits register as direct.
const PEPTIDE_ALIASES: Record<string, string[]> = {
  'semaglutide': ['semaglutide', 'ozempic', 'wegovy', 'rybelsus'],
  'tirzepatide': ['tirzepatide', 'mounjaro', 'zepbound'],
  'liraglutide': ['liraglutide', 'saxenda', 'victoza'],
  'retatrutide': ['retatrutide'],
  'survodutide': ['survodutide'],
  'orforglipron': ['orforglipron'],
  'bpc-157': ['bpc-157', 'bpc 157', 'bpc157'],
  'bpc-157-arginate': ['bpc-157 arginate', 'bpc arginate'],
  'tb-500': ['tb-500', 'tb 500', 'tb500'],
  'thymosin-beta-4': ['thymosin beta-4', 'thymosin beta 4', 'thymosin β4'],
  'thymosin-alpha-1': ['thymosin alpha-1', 'thymosin alpha 1', 'thymosin α1', 'zadaxin'],
  'sermorelin': ['sermorelin'],
  'ipamorelin': ['ipamorelin'],
  'cjc-1295': ['cjc-1295', 'cjc 1295', 'cjc1295'],
  'tesamorelin': ['tesamorelin', 'egrifta'],
  'gonadorelin': ['gonadorelin'],
  'ghk-cu': ['ghk-cu', 'ghk cu', 'copper peptide'],
  'ghk': ['ghk tripeptide'],
  'glutathione': ['glutathione'],
  'nad': ['nad+', 'nad plus', 'nicotinamide adenine'],
  'epitalon': ['epitalon', 'epithalon'],
  'selank': ['selank'],
  'semax': ['semax'],
  'dihexa': ['dihexa'],
  'dsip': ['dsip', 'delta sleep'],
  'mots-c': ['mots-c', 'mots c'],
  'ss-31': ['ss-31', 'elamipretide'],
  'humanin': ['humanin'],
  'kpv': ['kpv peptide'],
  'll-37': ['ll-37', 'cathelicidin'],
  'melanotan-ii': ['melanotan'],
  'bremelanotide': ['bremelanotide', 'pt-141', 'vyleesi'],
  'oxytocin': ['oxytocin'],
  'aod-9604': ['aod-9604', 'aod 9604', 'aod9604'],
  'pentosan-polysulfate': ['pentosan'],
  'collagen-peptides': ['collagen peptide'],
};

// Clinic theme keywords → peptide use-case slugs (common_use_cases values).
// Order in the array doesn't matter; we union use cases per clinic.
const THEME_TO_USE_CASES: Array<{ keywords: string[]; useCases: string[] }> = [
  { keywords: ['weight loss', 'weightloss', 'weight-loss', 'medi-weightloss', 'medical weight', 'glp-1', 'glp1'], useCases: ['weight-loss', 'body-composition'] },
  { keywords: ['hormone replacement', 'testosterone', 'trt', 'low-t', 'low t', 'hormone optimization', 'hormone therapy'], useCases: ['hormonal-health', 'anti-aging'] },
  { keywords: ['anti-aging', 'anti aging', 'antiaging', 'longevity', 'age management'], useCases: ['anti-aging', 'longevity'] },
  { keywords: ['regenerative', 'orthopedic', 'sports medicine', 'recovery', 'injury', 'joint', 'tendon'], useCases: ['healing', 'joint-health', 'muscle-growth'] },
  { keywords: ['iv hydration', 'iv therapy', 'iv lounge', 'iv drip', 'iv bar', 'infusion'], useCases: ['immune-support', 'anti-aging'] },
  { keywords: ['cognitive', 'brain', 'neuro', 'focus', 'memory', 'nootropic'], useCases: ['cognitive', 'neuroprotection'] },
  { keywords: ['sexual', 'sexual health', 'erectile', 'libido', 'intimacy'], useCases: ['sexual-health'] },
  { keywords: ['immune', 'autoimmune', 'chronic illness', 'lyme'], useCases: ['immune-support'] },
  { keywords: ['gut', 'digestive', 'crohn', 'ibs', 'leaky gut'], useCases: ['gut-health', 'healing'] },
  { keywords: ['skin', 'dermatology', 'aesthetic', 'med spa', 'medspa', 'medical spa'], useCases: ['skin-health', 'anti-aging'] },
  { keywords: ['sleep', 'insomnia'], useCases: ['sleep'] },
  { keywords: ['wellness', 'functional medicine', 'integrative', 'holistic', 'optimization'], useCases: ['anti-aging', 'immune-support', 'healing'] },
];

// Lower-is-better ranking helper.
function trustScoreKey(p: MinimalPeptide): number {
  return p.trust_score ?? -1;
}

function findDirectMentions(text: string, peptides: MinimalPeptide[]): MinimalPeptide[] {
  const hits: MinimalPeptide[] = [];
  const seen = new Set<string>();
  for (const p of peptides) {
    const aliases = PEPTIDE_ALIASES[p.slug];
    if (!aliases) continue;
    for (const alias of aliases) {
      if (text.includes(alias)) {
        if (!seen.has(p.slug)) {
          hits.push(p);
          seen.add(p.slug);
        }
        break;
      }
    }
  }
  hits.sort((a, b) => trustScoreKey(b) - trustScoreKey(a));
  return hits;
}

function findThemeMatches(
  text: string,
  peptides: MinimalPeptide[],
  excludeSlugs: Set<string>,
): MinimalPeptide[] {
  const matchedUseCases = new Set<string>();
  for (const { keywords, useCases } of THEME_TO_USE_CASES) {
    for (const kw of keywords) {
      if (text.includes(kw)) {
        for (const uc of useCases) matchedUseCases.add(uc);
        break;
      }
    }
  }
  if (matchedUseCases.size === 0) return [];

  const scored = peptides
    .filter(p => !excludeSlugs.has(p.slug))
    .map(p => {
      const peptideUseCases = p.common_use_cases ?? [];
      let overlap = 0;
      for (const uc of peptideUseCases) {
        if (matchedUseCases.has(uc)) overlap++;
      }
      return { p, overlap };
    })
    .filter(x => x.overlap > 0);

  // Sort by use-case overlap, then trust score.
  scored.sort((a, b) => {
    if (b.overlap !== a.overlap) return b.overlap - a.overlap;
    return trustScoreKey(b.p) - trustScoreKey(a.p);
  });
  return scored.map(x => x.p);
}

/**
 * Return peptides to link from a clinic page, ordered by contextual relevance
 * and padded with a rotated tail so every peptide still gets inbound links.
 *
 * @param clinic   Minimal clinic fields — id (for rotation) + name + description.
 * @param peptides Full peptide list (already sorted by trust_score DESC in caller).
 * @param limit    Target number of links to render (default 8).
 * @param rotationSource Separate list used for fill. Defaults to `peptides`.
 */
export function matchPeptidesForClinic(
  clinic: { id: number; name?: string | null; description?: string | null },
  peptides: MinimalPeptide[],
  limit = 8,
  rotationSource?: MinimalPeptide[],
): MatchedPeptide[] {
  const text = `${clinic.name ?? ''} ${clinic.description ?? ''}`.toLowerCase();

  const mentioned = findDirectMentions(text, peptides);
  const excludeAfterMentioned = new Set(mentioned.map(p => p.slug));
  const theme = findThemeMatches(text, peptides, excludeAfterMentioned);

  const result: MatchedPeptide[] = [];
  for (const p of mentioned) {
    if (result.length >= limit) break;
    result.push({ ...p, reason: 'mentioned' });
  }
  for (const p of theme) {
    if (result.length >= limit) break;
    result.push({ ...p, reason: 'theme' });
  }

  // Fill the remaining slots with rotated peptides so every peptide gets
  // some inbound links, even if no clinics match its use cases thematically.
  if (result.length < limit) {
    const used = new Set(result.map(p => p.slug));
    const source = rotationSource ?? peptides;
    const count = source.length;
    if (count > 0) {
      const offset = ((clinic.id % count) + count) % count;
      for (let i = 0; i < count && result.length < limit; i++) {
        const p = source[(offset + i) % count];
        if (used.has(p.slug)) continue;
        result.push({ ...p, reason: 'fill' });
        used.add(p.slug);
      }
    }
  }

  return result;
}
