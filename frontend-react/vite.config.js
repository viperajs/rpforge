import { fileURLToPath } from 'node:url';
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import { injectCsp } from './csp';
import { prerenderPages } from './prerender';
import { fetchServerCatalog, readBuildCatalog } from './buildPricing';
import { readBuildLaunchBonus } from './buildLaunchBonus';
/** On `vite build` only: the Content-Security-Policy <meta> (csp.ts), with the
 * API origin from VITE_API_URL — the same value the bundle calls. */
function contentSecurityPolicy(apiUrl) {
    return {
        name: 'rpforge-csp',
        apply: 'build',
        transformIndexHtml: { order: 'post', handler: (html) => injectCsp(html, apiUrl) },
    };
}
export default defineConfig(async ({ command, mode }) => {
    const env = { ...loadEnv(mode, '.', ''), ...process.env };
    const apiUrl = env.VITE_API_URL || 'http://localhost:8000';
    // Whether the first-purchase bonus still has slots, asked of the API the
    // bundle will call — on a build only; the dev server's page asks for itself.
    const launchBonus = command === 'build' ? await readBuildLaunchBonus(apiUrl) : false;
    // Whether the 2027 prices are live, asked of the same API (buildPricing.ts):
    // only the server knows, and the static text never quotes them before it does.
    const serverCatalog = command === 'build' ? await fetchServerCatalog(apiUrl) : null;
    return {
        plugins: [
            react(),
            contentSecurityPolicy(apiUrl),
            // After the bundle: dist/<landing page>/index.html with the page's text in it.
            prerenderPages(),
        ],
        // backend/pricing.py's catalog at build time (buildPricing.ts) — read in
        // src/lib/buildCatalog.ts by the prerendered pages and the head tags — and
        // the bonus slots (buildLaunchBonus.ts, src/lib/buildLaunchBonus.ts).
        define: {
            __BUILD_CATALOG__: JSON.stringify(readBuildCatalog(fileURLToPath(new URL('.', import.meta.url)), env, new Date(), serverCatalog)),
            __BUILD_LAUNCH_BONUS__: JSON.stringify(launchBonus),
        },
        server: {
            port: 5500,
            host: true,
            open: true,
        },
        preview: {
            port: 5500,
        },
    };
});
