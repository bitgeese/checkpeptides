import type { APIRoute } from 'astro';
import { getAllClinics, getAllStates, getCitiesByState } from '../lib/db';
import type { State } from '../lib/types';

export const GET: APIRoute = async () => {
  const today = new Date().toISOString().split('T')[0];

  const [clinics, states] = await Promise.all([
    getAllClinics(),
    getAllStates() as Promise<State[]>,
  ]);

  const clinicUrls = clinics.map(c => `  <url>
    <loc>https://checkpeptides.com/clinic/${c.slug}/</loc>
    <lastmod>${(c as any).updated_at ? (c as any).updated_at.split('T')[0] : today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>`);

  const stateUrls = states.map(s => `  <url>
    <loc>https://checkpeptides.com/clinics/${s.slug}/</loc>
    <lastmod>${today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>`);

  const cityUrls: string[] = [];
  for (const state of states) {
    const cities = await getCitiesByState(state.id);
    for (const city of cities) {
      cityUrls.push(`  <url>
    <loc>https://checkpeptides.com/clinics/${state.slug}/${city.slug}/</loc>
    <lastmod>${today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>`);
    }
  }

  const allUrls = [...stateUrls, ...cityUrls, ...clinicUrls];

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${allUrls.join('\n')}
</urlset>`;

  return new Response(xml, {
    headers: { 'Content-Type': 'application/xml' },
  });
};
