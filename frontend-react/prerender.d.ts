import type { Plugin } from 'vite';
/** Canonical origin — the apex redirects to www (src/lib/seo.ts SITE_URL). */
export declare const SITE_URL = "https://www.rpforge.co";
export interface PrerenderRoute {
    path: string;
    title: string;
    description: string;
    jsonLd?: object | object[];
}
export declare function escapeHtml(s: string): string;
/** The route's own <title>, description, canonical, Open Graph / Twitter
 * mirrors in place of the homepage's, and its JSON-LD blocks in order. */
export declare function applyHead(html: string, route: PrerenderRoute): string;
/** A page that must stay out of the index: robots noindex, no canonical (a
 * noindex page that names a canonical sends two signals), and its own title. */
export declare function noindexHead(html: string, title?: string): string;
/** The rendered app inside the (empty) root element. */
export declare function injectApp(html: string, appHtml: string): string;
/** dist-relative file for a route: "/esx-script-generator" → "esx-script-generator/index.html". */
export declare function routeFile(path: string): string;
/** dist-relative file for any prerendered page: "/" is dist/index.html. */
export declare function pageFile(path: string): string;
export interface Rewrite {
    source: string;
    destination: string;
}
/** The destination vercel.json's rewrites give `path`, or null. Only the two
 * forms vercel.json uses: "/:name(a|b)" (":name" in the destination is the
 * matched segment) and "/(a|b)". */
export declare function rewriteFor(path: string, rewrites: Rewrite[]): string | null;
export declare function prerenderPages(entry?: string): Plugin;
