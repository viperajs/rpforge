/** Server entry for the build-time prerender (prerender.ts): the whole app —
 * navbar, page, footer — rendered for one URL as a signed-out visitor sees it,
 * with the prices pricing.py set at build time (lib/buildCatalog.ts). Never
 * shipped to the browser. */
import { renderToString } from 'react-dom/server';
import { StaticRouter } from 'react-router';
import App from './App';
import { BUILD_CATALOG } from './lib/buildCatalog';
import { BUILD_CATALOG_V2, buildActionCredits } from './lib/buildCatalogV2';
import { EDITOR_PATH, editorFaqJsonLd } from './lib/checkerEditor';
import { GUIDE_PAGES, guideJsonLd } from './lib/guidePages';
import { HANDLING_PATH, handlingFaqJsonLd } from './lib/handling';
import { LANDING_PAGES, faqJsonLd } from './lib/landingPages';
import { PrerenderCatalog } from './lib/prerenderCatalog';
import { PUBLIC_PATHS } from './lib/routes';
import { CHECKER_PATH, checkerFaqJsonLd } from './lib/scriptChecker';
import { NOT_FOUND_SEO, ROUTE_SEO, SITE_URL } from './lib/seo';
import { siteJsonLd } from './lib/structuredData';

export function render(url: string): string {
  return renderToString(
    <PrerenderCatalog.Provider value={BUILD_CATALOG}>
      <StaticRouter location={url}>
        <App />
      </StaticRouter>
    </PrerenderCatalog.Provider>,
  );
}

/** Every indexable page carries the site's graph (lib/structuredData.ts). */
const site = siteJsonLd(SITE_URL, BUILD_CATALOG, BUILD_CATALOG_V2);

/** The indexable routes to prerender, with the head tags each one gets — the
 * same ROUTE_SEO entries RouteSeo applies in the browser. */
export const routes = [
  ...PUBLIC_PATHS.map((path) => {
    const seo = ROUTE_SEO[path];
    if (!seo?.description) throw new Error(`prerender: ROUTE_SEO has no description for ${path}`);
    // The Script Checker's FAQ rides along as FAQPage data, like a landing
    // page's; so do its editor page's and the Handling Tuner's.
    const faq = path === CHECKER_PATH ? checkerFaqJsonLd() : path === EDITOR_PATH ? editorFaqJsonLd()
      : path === HANDLING_PATH ? handlingFaqJsonLd(buildActionCredits('handling') ?? undefined) : null;
    const jsonLd = faq ? [site, faq] : [site];
    return { path, title: seo.title, description: seo.description, jsonLd };
  }),
  ...LANDING_PAGES.map((p) => ({
    path: p.path,
    title: p.title,
    description: p.description,
    jsonLd: [site, faqJsonLd(p)],
  })),
  ...GUIDE_PAGES.map((p) => ({
    path: p.path,
    title: p.title,
    description: p.description,
    jsonLd: [site, guideJsonLd(p, SITE_URL)],
  })),
];

/** dist/404.html: rendered for a path no route claims. */
export const notFound = { url: '/404', title: NOT_FOUND_SEO.title };
