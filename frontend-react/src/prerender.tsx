/** Server entry for the build-time prerender (prerender.ts): the whole app —
 * navbar, page, footer — rendered for one URL as a signed-out visitor sees it.
 * Never shipped to the browser. */
import { renderToString } from 'react-dom/server';
import { StaticRouter } from 'react-router-dom/server';
import App from './App';
import { LANDING_PAGES, faqJsonLd } from './lib/landingPages';

export function render(url: string): string {
  return renderToString(
    <StaticRouter location={url}>
      <App />
    </StaticRouter>,
  );
}

/** The routes to prerender, with the head tags each one gets. */
export const routes = LANDING_PAGES.map((p) => ({
  path: p.path,
  title: p.title,
  description: p.description,
  jsonLd: faqJsonLd(p),
}));
