/** The site's schema.org graph, put on every prerendered page (src/prerender.tsx):
 * the Organization with its profiles, the WebSite, and the app with its offers
 * — each pack at the price pricing.py set at build time (lib/buildCatalog.ts),
 * so the JSON-LD can't quote a price the page doesn't. Pure — the test loads
 * it straight in node. */
import { PACK_KEYS, type Catalog } from './catalog.ts';
import { SOCIAL_PROFILES } from './socials.ts';

/** The brand as written, and the forms people search for it by. */
const NAME = 'RP Forge';
const ALTERNATE_NAMES = ['RPForge'];

/** 499 → "4.99", schema.org's price format (no currency symbol). */
const price = (cents: number) => (cents / 100).toFixed(2);

export function siteJsonLd(origin: string, catalog: Catalog): object {
  const packs = PACK_KEYS.map((key) => catalog[key]);
  const amounts = packs.map((p) => p.amount_cents);
  const currency = packs[0].currency.toUpperCase();
  return {
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': 'Organization',
        '@id': `${origin}/#organization`,
        name: NAME,
        alternateName: ALTERNATE_NAMES,
        url: `${origin}/`,
        logo: `${origin}/icon-512.png`,
        sameAs: SOCIAL_PROFILES.map((s) => s.href),
      },
      {
        '@type': 'WebSite',
        '@id': `${origin}/#website`,
        url: `${origin}/`,
        name: NAME,
        alternateName: [...ALTERNATE_NAMES, 'rpforge.co'],
        inLanguage: 'en',
        publisher: { '@id': `${origin}/#organization` },
      },
      {
        '@type': 'SoftwareApplication',
        name: NAME,
        applicationCategory: 'DeveloperApplication',
        operatingSystem: 'Web browser',
        url: `${origin}/`,
        image: `${origin}/og-image.png`,
        description: 'AI tools that generate complete FiveM resources, convert scripts between ESX, QBCore and Qbox, and write GTA roleplay content.',
        publisher: { '@id': `${origin}/#organization` },
        offers: {
          '@type': 'AggregateOffer',
          priceCurrency: currency,
          lowPrice: price(Math.min(...amounts)),
          highPrice: price(Math.max(...amounts)),
          offerCount: packs.length,
          offers: packs.map((p) => ({
            '@type': 'Offer',
            name: p.label,
            price: price(p.amount_cents),
            priceCurrency: p.currency.toUpperCase(),
            url: `${origin}/pricing`,
            // Sale prices (launch, then Halloween) hold until the promo's end; regular ones have no end.
            ...(catalog.promo.active ? { priceValidUntil: catalog.promo.ends_at.slice(0, 10) } : {}),
          })),
        },
      },
    ],
  };
}
