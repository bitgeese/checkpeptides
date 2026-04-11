import type { APIRoute } from 'astro';

export const GET: APIRoute = () => {
  return new Response(`User-agent: *\nAllow: /\nSitemap: https://checkpeptides.com/sitemap-index.xml\n`);
};
