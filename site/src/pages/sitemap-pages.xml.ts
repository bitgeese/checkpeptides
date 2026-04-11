import type { APIRoute } from 'astro';

export const GET: APIRoute = () => {
  const today = new Date().toISOString().split('T')[0];

  const staticPages = [
    { url: 'https://checkpeptides.com/', priority: '1.0', changefreq: 'weekly' },
    { url: 'https://checkpeptides.com/peptides/', priority: '0.9', changefreq: 'weekly' },
    { url: 'https://checkpeptides.com/vendors/', priority: '0.9', changefreq: 'weekly' },
    { url: 'https://checkpeptides.com/clinics/', priority: '0.9', changefreq: 'weekly' },
    { url: 'https://checkpeptides.com/check/', priority: '0.8', changefreq: 'monthly' },
    { url: 'https://checkpeptides.com/alerts/', priority: '0.8', changefreq: 'weekly' },
    { url: 'https://checkpeptides.com/about/', priority: '0.6', changefreq: 'monthly' },
  ];

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${staticPages.map(p => `  <url>
    <loc>${p.url}</loc>
    <lastmod>${today}</lastmod>
    <changefreq>${p.changefreq}</changefreq>
    <priority>${p.priority}</priority>
  </url>`).join('\n')}
</urlset>`;

  return new Response(xml, {
    headers: { 'Content-Type': 'application/xml' },
  });
};
