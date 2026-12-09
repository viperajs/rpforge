/** Which URL gets which HTML (prerender.ts writes the files, vercel.json maps
 * the paths onto them; tests/routes.test.mjs keeps the two in step). Pure —
 * the test loads it straight in node.
 *
 * - PUBLIC_PATHS: indexable pages prerendered with their own text and head
 *   tags (the landing pages in lib/landingPages.ts come on top). `/` is
 *   dist/index.html itself.
 * - APP_PATHS: signed-in or transient pages and the old redirects: the empty
 *   app shell (dist/app.html, noindex) — the browser renders them.
 * - anything else: dist/404.html, which Vercel serves with a 404 status. */
export const PUBLIC_PATHS = ['/', '/scriptforge', '/pricing', '/fivem-script-checker', '/fivem-script-checker-editor', '/fivem-handling-tuner', '/terms', '/refund-policy', '/privacy'] as const;

export const APP_PATHS = ['/dashboard', '/admin', '/admin/abuse', '/reset-password', '/feedback', '/email-updates', '/verify-email', '/pay-crypto', '/generator', '/converter', '/fix'] as const;
