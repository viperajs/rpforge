/**
 * Записва по един `dist/<route>/index.html` с ВЕРНИТЕ мета данни за този route.
 *
 * ЗАЩО: `vercel.json` пренасочва всичко към `/index.html`, а per-route мета се
 * слагат от React чак след зареждане (`RouteSeo`). Google пуска JavaScript, но
 * unfurl-ърите на X, Discord, Reddit и форумите — не. Тоест всеки линк, който
 * публикуваме, се показваше с ЗАГЛАВИЕТО НА НАЧАЛНАТА СТРАНИЦА, а `og:url`
 * сочеше към `/`. Проверено на живо на 18.09: суровият HTML на `/pricing` и
 * `/scriptforge` е идентичен с този на `/`.
 *
 * Vercel проверява файловата система ПРЕДИ rewrite-овете, така че реален файл
 * на `dist/pricing/index.html` се сервира вместо shell-а. Същият механизъм,
 * заради който `robots.txt` е достъпен.
 *
 * Източникът на истината остава един: `src/lib/seo.ts` и `src/lib/blog.ts` се
 * транспилират с esbuild и се четат оттук. Нищо не се преписва на ръка.
 */
import { build } from 'esbuild';
import { mkdir, readFile, writeFile, rm } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const DIST = join(ROOT, 'dist');
const TMP = join(ROOT, 'node_modules', '.prerender-meta');

const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
  .replace(/>/g, '&gt;').replace(/"/g, '&quot;');

/** Заменя съдържанието на таг по атрибут; ако го няма, оставя HTML-а както е. */
function setMeta(html, selectorAttr, value) {
  const re = new RegExp(`(<meta[^>]*${selectorAttr}[^>]*content=")([^"]*)(")`, 'i');
  return re.test(html) ? html.replace(re, `$1${esc(value)}$3`) : html;
}

async function loadSource() {
  await rm(TMP, { recursive: true, force: true });
  await mkdir(TMP, { recursive: true });
  // Само двата файла с данни; и двата са чист TypeScript без React импорти в
  // частта, която ни трябва, затова ги бандълваме поотделно.
  await build({
    entryPoints: [join(ROOT, 'src/lib/blog.ts')],
    outfile: join(TMP, 'blog.mjs'), format: 'esm', bundle: true, logLevel: 'silent',
  });
  const blog = await import(pathToFileURL(join(TMP, 'blog.mjs')).href);

  // seo.ts внася react-router; взимаме само таблицата, като я бандълваме с
  // външни зависимости — ROUTE_SEO е чиста данна и не ги ползва.
  await build({
    entryPoints: [join(ROOT, 'src/lib/seo.ts')],
    outfile: join(TMP, 'seo.mjs'), format: 'esm', bundle: true, logLevel: 'silent',
    external: ['react', 'react-dom', 'react-router-dom'],
  });
  const seo = await import(pathToFileURL(join(TMP, 'seo.mjs')).href);
  return { POSTS: blog.POSTS, ROUTE_SEO: seo.ROUTE_SEO, SITE_URL: seo.SITE_URL,
           SITE_NAME: seo.SITE_NAME };
}

const { POSTS, ROUTE_SEO, SITE_URL, SITE_NAME } = await loadSource();

const routes = [];
for (const [path, cfg] of Object.entries(ROUTE_SEO)) {
  if (path === '/' || cfg.noindex) continue;       // „/" е самият index.html
  routes.push({ path, title: cfg.title, description: cfg.description });
}
for (const p of POSTS) {
  routes.push({
    path: `/blog/${p.slug}`,
    title: `${p.title} | ${SITE_NAME}`,
    description: p.description,
  });
}

const shell = await readFile(join(DIST, 'index.html'), 'utf8');
let written = 0;
for (const r of routes) {
  const url = `${SITE_URL}${r.path}`;
  let html = shell
    .replace(/<title>[^<]*<\/title>/i, `<title>${esc(r.title)}</title>`);
  html = setMeta(html, 'name="description"', r.description);
  html = setMeta(html, 'property="og:title"', r.title);
  html = setMeta(html, 'property="og:description"', r.description);
  html = setMeta(html, 'property="og:url"', url);
  html = setMeta(html, 'name="twitter:title"', r.title);
  html = setMeta(html, 'name="twitter:description"', r.description);
  if (/<link[^>]*rel="canonical"[^>]*>/i.test(html)) {
    html = html.replace(/(<link[^>]*rel="canonical"[^>]*href=")([^"]*)(")/i, `$1${url}$3`);
  } else {
    html = html.replace(/<\/head>/i, `  <link rel="canonical" href="${url}" />\n  </head>`);
  }
  const out = join(DIST, r.path.replace(/^\//, ''), 'index.html');
  await mkdir(dirname(out), { recursive: true });
  await writeFile(out, html, 'utf8');
  written++;
}
await rm(TMP, { recursive: true, force: true });
console.log(`prerender-meta: ${written} routes written`);
