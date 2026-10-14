import type { Plugin } from 'vite';
/** Canonical origin — the apex redirects to www (src/lib/seo.ts SITE_URL). */
export declare const SITE_URL = "https://www.rpforge.co";
export interface PrerenderRoute {
    path: string;
    title: string;
    description: string;
    jsonLd?: object;
}
export declare function escapeHtml(s: string): string;
/** The route's own <title>, description, canonical, Open Graph / Twitter
 * mirrors and JSON-LD in place of the homepage's. */
export declare function applyHead(html: string, route: PrerenderRoute): string;
/** The rendered app inside the (empty) root element. */
export declare function injectApp(html: string, appHtml: string): string;
/** dist-relative file for a route: "/esx-script-generator" → "esx-script-generator/index.html". */
export declare function routeFile(path: string): string;
export declare function prerenderPages(entry?: string): Plugin;
