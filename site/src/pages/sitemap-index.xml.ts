import type { APIRoute } from 'astro';

export const GET: APIRoute = () => {
  const sitemaps = [
    'sitemap-peptides.xml',
    'sitemap-clinics.xml',
    'sitemap-vendors.xml',
    'sitemap-pages.xml',
  ];

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${sitemaps.map(s => `  <sitemap><loc>https://checkpeptides.com/${s}</loc></sitemap>`).join('\n')}
</sitemapindex>`;

  return new Response(xml, {
    headers: { 'Content-Type': 'application/xml' },
  });
};
