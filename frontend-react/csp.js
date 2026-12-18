/** Content-Security-Policy for the built site (vite.config.ts injects it as a
 * <meta> on `vite build`; the dev server, which needs inline scripts for hot
 * reload, never gets it). Pure — tests/csp.test.mjs loads it straight in node.
 *
 * Scripts run only from this site, by the exact SHA-256 of each inline script
 * in index.html (none since Google Analytics moved behind the cookie banner,
 * src/lib/analytics.ts), and from the third parties the site really uses:
 * Google Analytics (after consent), Google sign-in, Vercel Analytics. No 'unsafe-inline'
 * or 'unsafe-eval' for scripts — an injected <script> or handler doesn't run.
 * The API origin comes from VITE_API_URL at build time, so moving the API never
 * needs this file edited. frame-ancestors can't live in a <meta>; vercel.json
 * sends it (with X-Frame-Options) as a header.
 *
 * Meta's Pixel (src/lib/metaTracking.ts) is allowed only in a build that has
 * VITE_META_PIXEL_ID (`metaPixel`): its script host, and www.facebook.com for
 * the events it sends (an image request or a fetch). Without the id the
 * policy names nothing of Meta's, so the Pixel could not load even if asked. */
import { createHash } from 'node:crypto';
export function scriptHash(code) {
    return `'sha256-${createHash('sha256').update(code, 'utf8').digest('base64')}'`;
}
/** Inline scripts the browser would run: no src=, and not data blocks such as
 * JSON-LD (type="application/ld+json"), which CSP doesn't govern. */
export function inlineScriptsOf(html) {
    const out = [];
    for (const m of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
        const attrs = m[1];
        if (/\bsrc\s*=/i.test(attrs))
            continue;
        const type = /\btype\s*=\s*["']?([^"'\s>]+)/i.exec(attrs)?.[1]?.toLowerCase();
        if (type && !['text/javascript', 'module', 'application/javascript'].includes(type))
            continue;
        out.push(m[2]);
    }
    return out;
}
export const META_PIXEL_HOSTS = { script: 'https://connect.facebook.net', events: 'https://www.facebook.com' };
export function buildCsp({ apiOrigin, inlineScripts, metaPixel = false }) {
    const meta = (...hosts) => (metaPixel ? hosts : []);
    const policy = {
        'default-src': ["'self'"],
        'script-src': [
            "'self'",
            ...inlineScripts.map(scriptHash),
            'https://www.googletagmanager.com',
            'https://accounts.google.com/gsi/client',
            'https://va.vercel-scripts.com',
            ...meta(META_PIXEL_HOSTS.script),
        ],
        // React and Framer Motion set styles through the DOM, but Google's sign-in
        // button injects a <style>; styles can't run code.
        'style-src': ["'self'", "'unsafe-inline'", 'https://fonts.googleapis.com', 'https://cdnjs.cloudflare.com',
            'https://accounts.google.com/gsi/style'],
        'font-src': ["'self'", 'https://fonts.gstatic.com', 'data:'],
        // Images the pages really show: the site's own files (framework logos,
        // icons), data: (the admin panel's QR code), blob: (screenshots, shown from
        // object URLs) and the image requests Google Analytics can fall back to.
        // Never a whole scheme: with `https:` here (until 2026-11-10) an injected
        // <img> could have sent anything to any site. A new image host needs an
        // entry, like a new script host does.
        'img-src': ["'self'", 'data:', 'blob:', 'https://*.google-analytics.com', 'https://*.googletagmanager.com',
            ...meta(META_PIXEL_HOSTS.events)],
        'media-src': ["'self'", 'blob:'],
        'connect-src': [
            "'self'",
            apiOrigin,
            'https://*.google-analytics.com',
            'https://*.analytics.google.com',
            'https://*.googletagmanager.com',
            'https://accounts.google.com/gsi/',
            'https://va.vercel-scripts.com',
            ...meta(META_PIXEL_HOSTS.events, META_PIXEL_HOSTS.script),
        ],
        // 'self': the UI Preview's frame (public/nui-preview.html), which carries
        // its own policy — a generated NUI page never runs under this one.
        'frame-src': ["'self'", 'https://accounts.google.com/gsi/'],
        'worker-src': ["'self'", 'blob:'],
        'object-src': ["'none'"],
        'base-uri': ["'self'"],
        'form-action': ["'self'"],
    };
    return Object.entries(policy).map(([k, v]) => `${k} ${[...new Set(v)].join(' ')}`).join('; ');
}
/** `html` with the policy as the first thing after <meta charset> (or first in
 * <head>), so it governs every script that follows. */
export function injectCsp(html, apiUrl, { metaPixel = false } = {}) {
    const csp = buildCsp({ apiOrigin: new URL(apiUrl).origin, inlineScripts: inlineScriptsOf(html), metaPixel });
    const tag = `<meta http-equiv="Content-Security-Policy" content="${csp}" />`;
    const charset = /<meta\s+charset=[^>]*>/i.exec(html);
    if (charset) {
        const at = charset.index + charset[0].length;
        return `${html.slice(0, at)}\n    ${tag}${html.slice(at)}`;
    }
    return html.replace(/<head([^>]*)>/i, (m) => `${m}\n    ${tag}`);
}
