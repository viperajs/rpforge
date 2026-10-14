import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import { injectCsp } from './csp';
import { prerenderPages } from './prerender';
/** On `vite build` only: the Content-Security-Policy <meta> (csp.ts), with the
 * API origin from VITE_API_URL — the same value the bundle calls. */
function contentSecurityPolicy(apiUrl) {
    return {
        name: 'rpforge-csp',
        apply: 'build',
        transformIndexHtml: { order: 'post', handler: (html) => injectCsp(html, apiUrl) },
    };
}
export default defineConfig(({ mode }) => {
    const env = { ...loadEnv(mode, '.', ''), ...process.env };
    return {
        plugins: [
            react(),
            contentSecurityPolicy(env.VITE_API_URL || 'http://localhost:8000'),
            // After the bundle: dist/<landing page>/index.html with the page's text in it.
            prerenderPages(),
        ],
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
