import { useEffect } from 'react';
import { useLocation } from 'react-router';
import { BUILD_CATALOG } from './buildCatalog';
import { BUILD_CATALOG_V2 } from './buildCatalogV2';
import { pricingDescription } from './creditsV2';
import { formatPrice, starterOffer } from './catalog';
import { EDITOR_PATH, EDITOR_SEO } from './checkerEditor';
import { GUIDE_PAGES } from './guidePages';
import { HANDLING_PATH, HANDLING_SEO } from './handling';
import { LANDING_PAGES } from './landingPages';
import { SALE_NAME } from './halloween';

/**
 * Canonical production origin.
 *
 * The apex domain 308-redirects to www (Vercel domain setting), so every
 * canonical/OG URL here must use the www host — pointing a canonical at the
 * apex would ask Google to index a URL that only ever redirects.
 */
export const SITE_URL = 'https://www.rpforge.co';
export const SITE_NAME = 'RP Forge';
export const DEFAULT_OG_IMAGE = `${SITE_URL}/og-image.png`;

export interface SeoOptions {
  /** Full <title>. Keep under ~60 characters where possible. */
  title: string;
  /** Meta description, ~150-160 characters. */
  description?: string;
  /** Route path used to build the canonical URL, e.g. "/pricing". Without
   * one the page has no canonical (the not-found page). */
  path?: string;
  /** Auth-only or transient routes: keep them out of the index entirely. */
  noindex?: boolean;
}

const INDEXABLE =
  'index, follow, max-image-preview:large, max-snippet:-1';
const NOT_INDEXABLE = 'noindex, nofollow';

function upsertMeta(selector: string, attrs: Record<string, string>) {
  let el = document.head.querySelector<HTMLMetaElement>(selector);
  if (!el) {
    el = document.createElement('meta');
    document.head.appendChild(el);
  }
  for (const [name, value] of Object.entries(attrs)) el.setAttribute(name, value);
}

function upsertCanonical(href: string | null) {
  if (href === null) {
    document.head.querySelector('link[rel="canonical"]')?.remove();
    return;
  }
  let el = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!el) {
    el = document.createElement('link');
    el.rel = 'canonical';
    document.head.appendChild(el);
  }
  el.href = href;
}

/**
 * Sets the per-route <head> tags a client-rendered SPA otherwise never gets:
 * title, description, canonical, robots, and the Open Graph / Twitter mirrors
 * that make a shared link render as a card instead of a bare URL.
 *
 * Only the title is restored on unmount. Everything else is left in place
 * because whichever route mounts next overwrites it, and index.html already
 * carries correct defaults for a cold load.
 */
export function useSeo({ title, description, path, noindex = false }: SeoOptions) {
  useEffect(() => {
    const previousTitle = document.title;
    const url = path === undefined ? null : `${SITE_URL}${path}`;

    document.title = title;
    upsertMeta('meta[name="robots"]', {
      name: 'robots',
      content: noindex ? NOT_INDEXABLE : INDEXABLE,
    });
    upsertCanonical(url);
    upsertMeta('meta[property="og:url"]', { property: 'og:url', content: url ?? SITE_URL });
    upsertMeta('meta[property="og:title"]', { property: 'og:title', content: title });
    upsertMeta('meta[name="twitter:title"]', { name: 'twitter:title', content: title });

    if (description) {
      upsertMeta('meta[name="description"]', { name: 'description', content: description });
      upsertMeta('meta[property="og:description"]', {
        property: 'og:description',
        content: description,
      });
      upsertMeta('meta[name="twitter:description"]', {
        name: 'twitter:description',
        content: description,
      });
    }

    return () => {
      document.title = previousTitle;
    };
  }, [title, description, path, noindex]);
}

/**
 * Single source of truth for per-route SEO.
 *
 * Keeping this as data (instead of a hook call in every page) means the map is
 * auditable in one place, and it also covers routes reached by a redirect or a
 * deep link that a page-local hook would miss.
 */
export const ROUTE_SEO: Record<string, SeoOptions> = {
  '/': {
    title: 'RP Forge — AI FiveM Script Generator for QBCore, ESX & Qbox',
    description:
      'Generate complete FiveM scripts, convert resources between ESX, QBCore and Qbox, and build GTA roleplay content with AI. Prepaid credit packs or a monthly plan.',
    path: '/',
  },
  '/scriptforge': {
    title: 'ScriptForge — AI FiveM Script Generator | RP Forge',
    description:
      'Describe a FiveM resource in plain English and get a validated multi-file Lua script, or paste an existing one and convert it between ESX, QBCore and Qbox.',
    path: '/scriptforge',
  },
  // Credits v2, when the build saw the server live on it (lib/buildCatalogV2.ts):
  // the plans and the Starter pack; else the packs pricing.py set at build time.
  '/pricing': BUILD_CATALOG_V2 ? {
    title: 'Pricing — RP Forge Credits and Monthly Plans',
    description: pricingDescription(BUILD_CATALOG_V2, formatPrice),
    path: '/pricing',
  } : {
    title: 'Pricing — Prepaid RP Forge Credits',
    // The Starter price pricing.py set at build time (lib/buildCatalog.ts).
    description:
      `Buy prepaid RP Forge credits from ${starterOffer(BUILD_CATALOG)}${BUILD_CATALOG.promo.active ? ` at ${SALE_NAME} prices` : ''}, or a monthly plan from ${formatPrice(BUILD_CATALOG.subscription.options[0].amount_cents, BUILD_CATALOG.subscription.currency)}. Pack credits never expire, every generator is unlocked, and each tool shows its credit cost before you generate.`,
    path: '/pricing',
  },
  // The free Script Checker (pages/ScriptChecker.tsx): the brief's title, word for word.
  '/fivem-script-checker': {
    title: 'Free FiveM Script Checker for QBCore, ESX and Qbox',
    description:
      'Paste or upload a FiveM resource and get fxmanifest, Lua sandbox, NUI focus and framework problems listed by file and line. Free, no account, code not kept.',
    path: '/fivem-script-checker',
  },
  // The checker from an editor (pages/CheckerEditor.tsx, lib/checkerEditor.ts).
  [EDITOR_PATH]: { ...EDITOR_SEO, path: EDITOR_PATH },
  // The Handling Tuner (pages/HandlingTuner.tsx, lib/handling.ts).
  [HANDLING_PATH]: { ...HANDLING_SEO, path: HANDLING_PATH },
  '/terms': {
    title: 'Terms of Service | RP Forge',
    description:
      'The terms governing your RP Forge account, credits, payments and use of AI-generated output, including your mandatory consumer rights.',
    path: '/terms',
  },
  '/refund-policy': {
    title: 'Refund Policy | RP Forge',
    description:
      'How refunds work for unused and already consumed RP Forge credits, including EU/EEA withdrawal rights and what happens on a technical error.',
    path: '/refund-policy',
  },
  '/privacy': {
    title: 'Privacy Policy | RP Forge',
    description:
      'What RP Forge stores — account data, prompts, generation history and payment records — why it is processed, and the rights you have over it.',
    path: '/privacy',
  },
  '/dashboard': {
    title: 'Dashboard | RP Forge',
    path: '/dashboard',
    noindex: true,
  },
  '/admin': {
    title: 'Admin | RP Forge',
    path: '/admin',
    noindex: true,
  },
  '/reset-password': {
    title: 'Reset Password | RP Forge',
    path: '/reset-password',
    noindex: true,
  },
  '/pay-crypto': {
    title: 'Pay with USDC | RP Forge',
    path: '/pay-crypto',
    noindex: true,
  },
  // Public landing pages: the same title/description the build prerenders.
  ...Object.fromEntries(LANDING_PAGES.map((p) => [p.path, { title: p.title, description: p.description, path: p.path }])),
  // Public guides (lib/guidePages.ts), prerendered like the landing pages.
  ...Object.fromEntries(GUIDE_PAGES.map((p) => [p.path, { title: p.title, description: p.description, path: p.path }])),
  // Only reachable from the one-time survey email.
  '/feedback': {
    title: 'Feedback | RP Forge',
    path: '/feedback',
    noindex: true,
  },
};

/** Any path ROUTE_SEO doesn't list: App.tsx renders NotFound there. */
export const NOT_FOUND_SEO: SeoOptions = {
  title: 'Page not found | RP Forge',
  noindex: true,
};

/** Applies ROUTE_SEO for the current location. Renders nothing. */
export function RouteSeo() {
  const { pathname } = useLocation();
  const normalized = pathname.length > 1 ? pathname.replace(/\/+$/, '') : '/';
  useSeo(ROUTE_SEO[normalized] ?? NOT_FOUND_SEO);
  return null;
}
