import type { APIRoute } from 'astro';
import { getAllPeptides, getUseCases, getAllComparisons } from '../lib/db';

export const GET: APIRoute = async () => {
  const [peptides, useCases, comparisons] = await Promise.all([
    getAllPeptides(),
    getUseCases(),
    getAllComparisons(),
  ]);

  const today = new Date().toISOString().split('T')[0];

  const peptideUrls = peptides.map(p => `  <url>
    <loc>https://checkpeptides.com/peptide/${p.slug}/</loc>
    <lastmod>${p.updated_at ? new Date(p.updated_at).toISOString().split('T')[0] : today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.9</priority>
  </url>`);

  const useCaseUrls = useCases.map(uc => `  <url>
    <loc>https://checkpeptides.com/peptides/${uc.slug}/</loc>
    <lastmod>${today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>`);

  const compareUrls = comparisons.map(c => `  <url>
    <loc>https://checkpeptides.com/compare/${c.slug}/</loc>
    <lastmod>${c.updated_at ? new Date(c.updated_at).toISOString().split('T')[0] : today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>`);

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${[...peptideUrls, ...useCaseUrls, ...compareUrls].join('\n')}
</urlset>`;

  return new Response(xml, {
    headers: { 'Content-Type': 'application/xml' },
  });
};
