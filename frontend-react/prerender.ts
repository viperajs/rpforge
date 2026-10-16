/** Build-time prerender of the public pages (src/lib/routes.ts PUBLIC_PATHS
 * and the landing pages in src/lib/landingPages.ts).
 *
 * The site is a client-rendered SPA: an empty <div id="root"> is all a crawler
 * that doesn't run JavaScript would see. After `vite build` writes dist/, this
 * plugin builds src/prerender.tsx for Node and writes, from the built
 * index.html (CSP <meta> included):
 * - dist/index.html and dist/<route>/index.html for every public page: its
 *   title, description, canonical and social tags, its FAQ as JSON-LD, and the
 *   rendered page inside #root;
 * - dist/app.html, the empty shell with noindex for the pages the browser
 *   renders on its own (routes.ts APP_PATHS);
 * - dist/404.html, the rendered Not found page with noindex, which Vercel
 *   serves with a 404 status for any path vercel.json doesn't map.
 * vercel.json maps the paths onto those files (and `vite preview` reads the
 * same rewrites, below); in the browser main.tsx's createRoot replaces the
 * static markup with the live app.
 *
 * The string helpers are pure — tests/prerender.test.mjs loads this file
 * straight in node. */
import { existsSync, readFileSync } from 'node:fs';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import type { Plugin, ResolvedConfig } from 'vite';

/** Canonical origin — the apex redirects to www (src/lib/seo.ts SITE_URL). */
export const SITE_URL = 'https://www.rpforge.co';

export interface PrerenderRoute {
  path: string;
  title: string;
  description: string;
  jsonLd?: object | object[];
}

export function escapeHtml(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/** `html` with attribute `attr` of the one tag `tag` matches set to `value`.
 * A tag that isn't there is an error: index.html changed, and shipping the
 * homepage's tags on another page would be worse than a failed build. */
function setAttr(html: string, tag: RegExp, attr: string, value: string): string {
  const m = tag.exec(html);
  if (!m) throw new Error(`prerender: no tag matching ${tag} in index.html`);
  const attrRe = new RegExp(`(\\s${attr}\\s*=\\s*)"[^"]*"`);
  if (!attrRe.test(m[0])) throw new Error(`prerender: ${m[0]} has no ${attr}`);
  const updated = m[0].replace(attrRe, `$1"${escapeHtml(value)}"`);
  return html.slice(0, m.index) + updated + html.slice(m.index + m[0].length);
}

const metaTag = (key: 'name' | 'property', value: string) =>
  new RegExp(`<meta\\b[^>]*\\s${key}="${value.replace(/[.:]/g, '\\$&')}"[^>]*>`);

/** The route's own <title>, description, canonical, Open Graph / Twitter
 * mirrors in place of the homepage's, and its JSON-LD blocks in order. */
export function applyHead(html: string, route: PrerenderRoute): string {
  const url = `${SITE_URL}${route.path}`;
  if (!/<title>[\s\S]*?<\/title>/.test(html)) throw new Error('prerender: no <title> in index.html');
  let out = html.replace(/<title>[\s\S]*?<\/title>/, `<title>${escapeHtml(route.title)}</title>`);
  out = setAttr(out, metaTag('name', 'description'), 'content', route.description);
  out = setAttr(out, /<link\b[^>]*\srel="canonical"[^>]*>/, 'href', url);
  out = setAttr(out, metaTag('property', 'og:url'), 'content', url);
  out = setAttr(out, metaTag('property', 'og:title'), 'content', route.title);
  out = setAttr(out, metaTag('property', 'og:description'), 'content', route.description);
  out = setAttr(out, metaTag('name', 'twitter:title'), 'content', route.title);
  out = setAttr(out, metaTag('name', 'twitter:description'), 'content', route.description);
  for (const data of route.jsonLd === undefined ? [] : [route.jsonLd].flat()) {
    // '<' escaped so no string in the data can close the script element.
    const json = JSON.stringify(data).replace(/</g, '\\u003c');
    out = out.replace('</head>', `  <script type="application/ld+json">${json}</script>\n  </head>`);
  }
  return out;
}

/** A page that must stay out of the index: robots noindex, no canonical (a
 * noindex page that names a canonical sends two signals), and its own title. */
export function noindexHead(html: string, title?: string): string {
  let out = setAttr(html, metaTag('name', 'robots'), 'content', 'noindex');
  const canonical = /[ \t]*<link\b[^>]*\srel="canonical"[^>]*>\n?/;
  if (!canonical.test(out)) throw new Error('prerender: no canonical in index.html');
  out = out.replace(canonical, '');
  if (title !== undefined) out = out.replace(/<title>[\s\S]*?<\/title>/, `<title>${escapeHtml(title)}</title>`);
  return out;
}

/** The rendered app inside the (empty) root element. */
export function injectApp(html: string, appHtml: string): string {
  const root = '<div id="root"></div>';
  if (html.split(root).length !== 2) throw new Error('prerender: index.html must have exactly one empty #root');
  return html.replace(root, `<div id="root">${appHtml}</div>`);
}

/** dist-relative file for a route: "/esx-script-generator" → "esx-script-generator/index.html". */
export function routeFile(path: string): string {
  if (!/^\/[a-z0-9]+(?:-[a-z0-9]+)*$/.test(path)) throw new Error(`prerender: unsupported route ${path}`);
  return `${path.slice(1)}/index.html`;
}

/** dist-relative file for any prerendered page: "/" is dist/index.html. */
export function pageFile(path: string): string {
  return path === '/' ? 'index.html' : routeFile(path);
}

export interface Rewrite {
  source: string;
  destination: string;
}

/** The destination vercel.json's rewrites give `path`, or null. Only the two
 * forms vercel.json uses: "/:name(a|b)" (":name" in the destination is the
 * matched segment) and "/(a|b)". */
export function rewriteFor(path: string, rewrites: Rewrite[]): string | null {
  for (const { source, destination } of rewrites) {
    const m = /^\/(?::(\w+))?\(([^()]+)\)$/.exec(source);
    if (!m) throw new Error(`prerender: unsupported vercel.json rewrite ${source}`);
    const hit = new RegExp(`^/(${m[2]})$`).exec(path);
    if (hit) return m[1] ? destination.replace(`:${m[1]}`, hit[1]) : destination;
  }
  return null;
}

/** Providers read localStorage in their state initialisers; a signed-out
 * visitor's is empty. Installed only around the render. */
function withEmptyStorage<T>(fn: () => T): T {
  const g = globalThis as Record<string, unknown>;
  const had = Object.prototype.hasOwnProperty.call(g, 'localStorage');
  const previous = Object.getOwnPropertyDescriptor(g, 'localStorage');
  const store = new Map<string, string>();
  Object.defineProperty(g, 'localStorage', {
    configurable: true,
    value: {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => { store.set(k, String(v)); },
      removeItem: (k: string) => { store.delete(k); },
      clear: () => store.clear(),
      key: (i: number) => [...store.keys()][i] ?? null,
      get length() { return store.size; },
    },
  });
  try {
    return fn();
  } finally {
    if (had && previous) Object.defineProperty(g, 'localStorage', previous);
    else delete g.localStorage;
  }
}

interface ServerEntry {
  render(url: string): string;
  routes: PrerenderRoute[];
  notFound: { url: string; title: string };
}

export function prerenderPages(entry = 'src/prerender.tsx'): Plugin {
  let config: ResolvedConfig;
  return {
    name: 'rpforge-prerender',
    apply: (_, env) => env.command === 'build' || !!env.isPreview,
    configResolved(resolved) { config = resolved; },
    // `vite preview` serves what production does: vercel.json's rewrites, a
    // file that exists as itself, and dist/404.html with a 404 for the rest
    // (its own fallback would hand every path the homepage).
    configurePreviewServer(server) {
      const distDir = resolve(config.root, config.build.outDir);
      const { rewrites } = JSON.parse(readFileSync(resolve(config.root, 'vercel.json'), 'utf8')) as { rewrites: Rewrite[] };
      server.middlewares.use((req, res, next) => {
        const [path, query] = (req.url ?? '').split(/\?(.*)/s, 2);
        const target = rewriteFor(path, rewrites);
        if (target) {
          req.url = `${target}${query ? `?${query}` : ''}`;
        } else if (path !== '/' && !existsSync(join(distDir, decodeURIComponent(path)))) {
          res.statusCode = 404;
          res.setHeader('Content-Type', 'text/html; charset=utf-8');
          res.end(readFileSync(join(distDir, '404.html')));
          return;
        }
        next();
      });
    },
    async closeBundle() {
      if (config.command !== 'build' || config.build.ssr) return;
      const { build } = await import('vite');
      const serverDir = resolve(config.root, 'node_modules/.rpforge-prerender');
      // configFile: false — this nested build must not load the plugins (and
      // this one) again; esbuild compiles the TSX from tsconfig on its own. The
    // app's build-time constants (vite.config.ts `define`) come along.
      await build({
        root: config.root,
        mode: config.mode,
        configFile: false,
        logLevel: 'warn',
        define: config.define,
        build: {
          ssr: entry,
          outDir: serverDir,
          emptyOutDir: true,
          rollupOptions: { output: { entryFileNames: 'prerender.mjs', format: 'es' } },
        },
      });
      const server = (await import(`${pathToFileURL(join(serverDir, 'prerender.mjs')).href}?t=${Date.now()}`)) as ServerEntry;
      const distDir = resolve(config.root, config.build.outDir);
      const template = await readFile(join(distDir, 'index.html'), 'utf8');
      const write = async (name: string, html: string) => {
        const file = join(distDir, name);
        await mkdir(dirname(file), { recursive: true });
        await writeFile(file, html);
      };
      for (const route of server.routes) {
        const appHtml = withEmptyStorage(() => server.render(route.path));
        await write(pageFile(route.path), injectApp(applyHead(template, route), appHtml));
      }
      await write('app.html', noindexHead(template));
      const notFound = withEmptyStorage(() => server.render(server.notFound.url));
      await write('404.html', injectApp(noindexHead(template, server.notFound.title), notFound));
      config.logger.info(`prerendered ${server.routes.length} pages: ${server.routes.map((r) => r.path).join(' ')} + app.html, 404.html`);
    },
  };
}
