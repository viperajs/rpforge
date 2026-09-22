import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { postBySlug } from './blog';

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
  /** Route path used to build the canonical URL, e.g. "/pricing". */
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

function upsertCanonical(href: string) {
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
export function useSeo({ title, description, path = '/', noindex = false }: SeoOptions) {
  useEffect(() => {
    const previousTitle = document.title;
    const url = `${SITE_URL}${path}`;

    document.title = title;
    upsertMeta('meta[name="robots"]', {
      name: 'robots',
      content: noindex ? NOT_INDEXABLE : INDEXABLE,
    });
    upsertCanonical(url);
    upsertMeta('meta[property="og:url"]', { property: 'og:url', content: url });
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
      'Generate complete FiveM scripts, convert resources between ESX, QBCore and Qbox, and build GTA roleplay content with AI. Prepaid credits, no subscription.',
    path: '/',
  },
  '/scriptforge': {
    title: 'ScriptForge — AI FiveM Script Generator | RP Forge',
    description:
      'Describe a FiveM resource in plain English and get a validated multi-file Lua script, or paste an existing one and convert it between ESX, QBCore and Qbox.',
    path: '/scriptforge',
  },
  '/generator': {
    title: 'Prompt Builder — Turn an Idea Into a FiveM Prompt | RP Forge',
    description:
      'Type an idea like "a drug script" and the Prompt Builder expands it into a detailed, framework-aware FiveM generation prompt before you spend a credit.',
    path: '/generator',
  },
  '/pricing': {
    title: 'Pricing — Prepaid RP Forge Credits',
    description:
      'Buy prepaid RP Forge credits from €4.99 for 10. Credits never expire, every generator is unlocked, and each tool shows its credit cost before you generate.',
    path: '/pricing',
  },
  '/blog': {
    title: 'Blog — Notes on building for FiveM | RP Forge',
    description:
      'What breaks in FiveM resources and why — server-side security, framework conversion, and what static validation can and cannot prove.',
    path: '/blog',
  },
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
};

/**
 * Blog posts are data, not routes, so they have no ROUTE_SEO entry. Without
 * this every article would inherit the homepage title and description — which
 * defeats the reason the articles exist. Resolve them from POSTS instead.
 */
function seoForPath(normalized: string): SeoOptions {
  if (normalized.startsWith('/blog/')) {
    const post = postBySlug(normalized.slice('/blog/'.length));
    if (post) {
      return {
        title: `${post.title} | ${SITE_NAME}`,
        description: post.description,
        path: normalized,
      };
    }
    // Unknown slug renders a "post not found" page — keep it out of the index.
    return { ...ROUTE_SEO['/blog'], path: normalized, noindex: true };
  }
  return ROUTE_SEO[normalized] ?? ROUTE_SEO['/'];
}

/** Applies ROUTE_SEO for the current location. Renders nothing. */
export function RouteSeo() {
  const { pathname } = useLocation();
  const normalized = pathname.length > 1 ? pathname.replace(/\/+$/, '') : '/';
  useSeo(seoForPath(normalized));
  return null;
}
