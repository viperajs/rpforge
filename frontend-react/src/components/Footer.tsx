import type { ReactNode } from 'react';
import { Link } from 'react-router';
import BrandMark from './BrandMark';
import { EDITOR_PATH } from '../lib/checkerEditor';
import { GUIDE_LINK_LABELS, GUIDE_PAGES } from '../lib/guidePages';
import { HANDLING_PATH } from '../lib/handling';
import { LANDING_LINK_LABELS, LANDING_PAGES } from '../lib/landingPages';
import { SOCIAL_PROFILES, type SocialLabel } from '../lib/socials';
import { setBuddyHidden, useBuddyHidden } from '../lib/buddyBus';
import { openCookieSettings, useConsent } from '../lib/cookieConsent';

// Brand marks are filled logos, so they live here rather than in the stroke-based Icon set.
// The profiles themselves are lib/socials.ts (the JSON-LD's sameAs reads them too).
const ICONS: Record<SocialLabel, ReactNode> = {
  TikTok: <path fill="currentColor" d="M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z" />,
  X: <path fill="currentColor" d="M18.901 1.153h3.68l-8.04 9.19L24 22.846h-7.406l-5.8-7.584-6.638 7.584H.474l8.6-9.83L0 1.154h7.594l5.243 6.932ZM17.61 20.644h2.039L6.486 3.24H4.298Z" />,
  Instagram: (
    <g fill="none" stroke="currentColor" strokeWidth={2}>
      <rect x="2.5" y="2.5" width="19" height="19" rx="5.5" />
      <circle cx="12" cy="12" r="4.25" />
      <circle cx="17.6" cy="6.4" r="0.6" fill="currentColor" />
    </g>
  ),
  YouTube: <path fill="currentColor" d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z" />,
  Discord: <path fill="currentColor" d="M20.317 4.37a19.79 19.79 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.865-.608 1.25a18.27 18.27 0 0 0-5.487 0 12.64 12.64 0 0 0-.617-1.25.077.077 0 0 0-.079-.037A19.74 19.74 0 0 0 3.677 4.37a.07.07 0 0 0-.032.028C.533 9.046-.32 13.58.099 18.058a.082.082 0 0 0 .031.056 19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028c.462-.63.873-1.295 1.226-1.994a.076.076 0 0 0-.042-.106 13.1 13.1 0 0 1-1.872-.892.077.077 0 0 1-.008-.128c.126-.094.252-.192.372-.291a.074.074 0 0 1 .078-.01c3.928 1.793 8.18 1.793 12.061 0a.074.074 0 0 1 .079.009c.12.099.246.198.373.292a.077.077 0 0 1-.007.128 12.3 12.3 0 0 1-1.873.891.077.077 0 0 0-.041.107c.36.698.772 1.363 1.225 1.993a.076.076 0 0 0 .084.029 19.84 19.84 0 0 0 6.002-3.03.077.077 0 0 0 .032-.055c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 0 0-.031-.029ZM8.02 15.331c-1.183 0-2.157-1.086-2.157-2.419 0-1.333.956-2.419 2.157-2.419 1.21 0 2.176 1.095 2.157 2.42 0 1.332-.956 2.418-2.157 2.418Zm7.975 0c-1.183 0-2.157-1.086-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.095 2.157 2.42 0 1.332-.946 2.418-2.157 2.418Z" />,
};

const COLUMNS: { title: string; links: { to: string; label: string }[] }[] = [
  {
    title: 'Product',
    links: [
      { to: '/scriptforge', label: 'ScriptForge' },
      { to: '/scriptforge?mode=convert', label: 'Converter' },
      { to: '/scriptforge?mode=fix', label: 'Fix my script' },
      { to: '/fivem-script-checker', label: 'Script checker (free)' },
      { to: EDITOR_PATH, label: 'Script checker in your editor' },
      { to: HANDLING_PATH, label: 'Handling tuner' },
      { to: '/pricing', label: 'Pricing' },
    ],
  },
  {
    title: 'Generators and guides',
    links: [
      ...LANDING_PAGES.map((p) => ({ to: p.path, label: LANDING_LINK_LABELS[p.path] })),
      ...GUIDE_PAGES.map((p) => ({ to: p.path, label: GUIDE_LINK_LABELS[p.path] })),
    ],
  },
  {
    title: 'Legal',
    links: [
      { to: '/terms', label: 'Terms' },
      { to: '/privacy', label: 'Privacy' },
      { to: '/refund-policy', label: 'Refund policy' },
    ],
  },
];

/** Reopens the cookie banner, while there is anything to choose (lib/consent.ts). */
function CookieSettings() {
  const { hasChoices } = useConsent();
  if (!hasChoices) return null;
  return (
    <li><button type="button" className="footer-link" onClick={() => openCookieSettings()}>Cookie settings</button></li>
  );
}

/** The way back for Forge, the helper in the corner, once it was hidden. */
function ShowBuddy() {
  const hidden = useBuddyHidden();
  if (!hidden) return null;
  return (
    <button type="button" className="footer-link text-xs" onClick={() => setBuddyHidden(false)}>
      Show the Forge helper
    </button>
  );
}

export default function Footer() {
  return (
    <footer className="relative z-10 mt-10 border-t border-line sm:mt-16">
      <div className="footer-grid page py-10 grid grid-cols-2 gap-x-6 gap-y-8 sm:gap-10 sm:py-14 lg:grid-cols-[1.4fr_1fr_1fr_1fr]">
        <div className="col-span-2 sm:col-span-1">
          <div className="mb-3 flex items-center gap-2.5">
            <BrandMark height={20} />
            <span className="text-xl font-bold font-display tracking-tight">RP <span className="text-gradient">Forge</span></span>
          </div>
          <p className="text-sm text-subtle max-w-xs">
            Describe a FiveM resource and get the files. Convert scripts between QBCore, ESX and Qbox.
          </p>
          <div className="mt-4 -ml-2.5 flex flex-wrap items-center gap-0.5">
            {SOCIAL_PROFILES.map(({ label, href }) => (
              <a
                key={label}
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={`RP Forge on ${label}`}
                title={label}
                className="icon-btn"
              >
                <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">
                  {ICONS[label]}
                </svg>
              </a>
            ))}
          </div>
        </div>
        {COLUMNS.map((col) => (
          <nav key={col.title} aria-label={col.title} className={col.title === 'Legal' ? 'footer-legal col-span-2 sm:col-span-1' : undefined}>
            <div className="field-label mb-3">{col.title}</div>
            <ul className="flex flex-col gap-1.5">
              {col.links.map((l) => (
                <li key={l.to}><Link to={l.to} className="footer-link">{l.label}</Link></li>
              ))}
              {col.title === 'Legal' && <CookieSettings />}
            </ul>
          </nav>
        ))}
      </div>
      <div className="page pb-8 flex flex-wrap items-center justify-between gap-2 text-xs text-faint">
        <span>© 2026 RP Forge</span>
        <ShowBuddy />
      </div>
    </footer>
  );
}
