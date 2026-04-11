import type { APIRoute } from 'astro';
import { getAllVendors } from '../lib/db';

export const GET: APIRoute = async () => {
  const vendors = await getAllVendors();
  const today = new Date().toISOString().split('T')[0];

  const vendorUrls = vendors.map(v => `  <url>
    <loc>https://checkpeptides.com/vendor/${v.slug}/</loc>
    <lastmod>${(v as any).updated_at ? (v as any).updated_at.split('T')[0] : today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>`);

  const indexUrl = `  <url>
    <loc>https://checkpeptides.com/vendors/</loc>
    <lastmod>${today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.9</priority>
  </url>`;

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${[indexUrl, ...vendorUrls].join('\n')}
</urlset>`;

  return new Response(xml, {
    headers: { 'Content-Type': 'application/xml' },
  });
};
