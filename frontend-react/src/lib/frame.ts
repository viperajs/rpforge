/** The page frame's classes (components/Layout.tsx). The chat is an app-style
 * page: exactly one viewport tall, its thread and sidebar scrolling inside.
 * Sized by flex rather than a guessed navbar height, so the email-verification
 * banner and every navbar breakpoint fit. It has no footer.
 *
 * `main` is never a stacking context (no z-index): the fixed layers a page
 * opens — the chat's history drawer (z 60) and its scrim (z 55) below md,
 * every .modal-overlay (z 1000) — have to cover the sticky navbar (z 50). With
 * `z-10` on main they were all capped under it, and at phone width the navbar
 * hid the history drawer's New chat and Close buttons. */
export function frameClasses(pathname: string): { frame: string; main: string; footer: boolean } {
  return pathname === '/scriptforge'
    ? { frame: 'h-dvh flex flex-col overflow-hidden', main: 'flex-1 min-h-0 flex flex-col relative', footer: false }
    : { frame: 'min-h-screen flex flex-col', main: 'flex-1 relative', footer: true };
}

/** The toast stack (lib/toast.tsx), fixed at the bottom right. It has no
 * left inset, so a toast whose text wraps grows leftwards until max-width
 * stops it: below sm that cap is the viewport minus the 16 px gutter on each
 * side (max-w-sm from right-6 had put it flush against the left edge at 375). */
export const toastStackClasses =
  'fixed bottom-6 right-4 sm:right-6 z-[9999] flex flex-col gap-2 max-w-[calc(100%-2rem)] sm:max-w-sm';

/** What the navbar's account menu and its phone drawer close on: every
 * navigation, not only a new page. React Router gives each one its own key,
 * also a hash or query change and a link to the URL already shown (a replace).
 * Keyed on the pathname, a pick that stayed on the page — My scripts from
 * /dashboard, Account on /dashboard, Convert or Fix in the chat — left the menu
 * or drawer open over it. */
export const navMenuKey = (location: { key: string }): string => location.key;

/** The top-level links, in order, highlighted by their own rule rather than
 * NavLink's path match: Convert and Fix open the chat in their mode (neither
 * has a page of its own) and the chat keeps ?mode=convert / ?mode=fix in the
 * URL while that mode is on, so exactly one of ScriptForge / Convert / Fix is
 * lit. The free Script Checker sits with the tools, with a "Free" badge — it
 * is the one thing on the bar that costs nothing — and the Handling Tuner
 * (2026-11-26) after it, before Pricing: its file check is free too, but a
 * tune costs a credit, so it carries no badge. The desktop bar and the phone
 * drawer render this same list, signed in or out. */
export type NavItem = { to: string; label: string; badge?: string; active: (pathname: string, search: string) => boolean };

const chatMode = (search: string) => new URLSearchParams(search).get('mode');

export const NAV_LINKS: NavItem[] = [
  { to: '/', label: 'Home', active: (p) => p === '/' },
  { to: '/scriptforge', label: 'ScriptForge', active: (p, s) => p === '/scriptforge' && !['convert', 'fix'].includes(chatMode(s) ?? '') },
  { to: '/scriptforge?mode=convert', label: 'Convert', active: (p, s) => p === '/scriptforge' && chatMode(s) === 'convert' },
  { to: '/scriptforge?mode=fix', label: 'Fix', active: (p, s) => p === '/scriptforge' && chatMode(s) === 'fix' },
  { to: '/fivem-script-checker', label: 'Script Checker', badge: 'Free', active: (p) => p === '/fivem-script-checker' },
  { to: '/fivem-handling-tuner', label: 'Handling', active: (p) => p === '/fivem-handling-tuner' },
  { to: '/pricing', label: 'Pricing', active: (p) => p === '/pricing' },
];

/** The signed-in user's entries, in order. The navbar's account menu and its
 * phone drawer both render this list: each had its own, and the drawer never
 * got My scripts when the menu did. `active` is the drawer's highlight, read
 * from the hash too — Account and My scripts share /dashboard, and NavLink's
 * path match lit both. */
export type AccountLink = {
  to: string;
  label: string;
  icon: 'user' | 'history' | 'shield';
  active: (pathname: string, hash: string) => boolean;
};

export const accountLinks = (isAdmin: boolean): AccountLink[] => [
  { to: '/dashboard', label: 'Account', icon: 'user', active: (p, h) => p === '/dashboard' && h !== '#history' },
  { to: '/dashboard#history', label: 'My scripts', icon: 'history', active: (p, h) => p === '/dashboard' && h === '#history' },
  ...(isAdmin ? [{ to: '/admin', label: 'Admin', icon: 'shield' as const, active: (p: string) => p === '/admin' }] : []),
];
