// Renders the site's real components in node, as the prerender does: Vite
// compiles the .tsx, react-dom/server turns them into HTML. Not a test file
// (npm test runs tests/*.test.mjs); a test that uses it closes it at the end.
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { readBuildCatalog } from '../buildPricing.ts';

const root = fileURLToPath(new URL('..', import.meta.url));

export async function renderer() {
  const vite = await createServer({
    root, configFile: false, logLevel: 'error', appType: 'custom',
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    optimizeDeps: { noDiscovery: true, include: [] },
    // vite.config.ts's build constants, without asking any server.
    define: {
      __BUILD_CATALOG__: JSON.stringify(readBuildCatalog(root, {}, new Date(), null)),
      __BUILD_LAUNCH_BONUS__: 'false',
      __BUILD_CATALOG_V2__: 'null',
    },
  });
  return {
    load: (path) => vite.ssrLoadModule(path),
    html: (component, props) => renderToStaticMarkup(createElement(component, props)),
    close: () => vite.close(),
  };
}

/** Every element of a rendered (hook-free) component's tree, depth first, so
 * a test can press its buttons without a browser. */
export function elements(node) {
  if (Array.isArray(node)) return node.flatMap(elements);
  if (!node || typeof node !== 'object' || !node.props) return [];
  return [node, ...elements(node.props.children)];
}

/** The text an element shows. */
export function textOf(node) {
  if (Array.isArray(node)) return node.map(textOf).join('');
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  return node?.props ? textOf(node.props.children) : '';
}
