import type { APIRoute } from 'astro';
import { CATEGORIES } from '../config/site';
import { getPosts, getSeriesMap, postUrl, seriesUrl } from '../lib/content';
import { url } from '../lib/url';

const escape = (value: string) => value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');

export const GET: APIRoute = async ({ site }) => {
  const [posts, series] = await Promise.all([getPosts(), getSeriesMap()]);
  const entries = [
    ...['/', '/search/', '/books/', ...CATEGORIES.map(category => '/' + category.key + '/')].map(path => ({ path: url(path) })),
    ...Array.from(new Set(posts.map(post => post.data.series.id)), id => ({ path: seriesUrl(series.get(id)!) })),
    ...posts.map(post => ({ path: postUrl(post, series), lastmod: (post.data.revisions?.at(-1)?.date ?? post.data.date).toISOString().slice(0, 10) })),
  ];
  const nodes = entries.map(({ path, ...entry }) =>
    '<url><loc>' + escape(new URL(path, site).href) + '</loc>' +
    ('lastmod' in entry ? '<lastmod>' + entry.lastmod + '</lastmod>' : '') + '</url>');
  return new Response(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    nodes.join('\n') + '\n</urlset>', { headers: { 'Content-Type': 'application/xml; charset=utf-8' } },
  );
};
