import Icon from './Icon';
import { Link, useLocation } from 'react-router';
import { useAuth } from '../lib/auth';
import { useEffect, useRef, useState } from 'react';
import AuthModal from './AuthModal';
import BrandMark from './BrandMark';
import UsageBadge from './UsageBadge';
import { NAV_LINKS, type NavItem, accountLinks, navMenuKey } from '../lib/frame';
import { Pumpkin, useHalloween } from './Halloween';
import { SantaHat, useChristmas } from './Christmas';
import { setBuddyHidden, useBuddyHidden } from '../lib/buddyBus';

/** A top-level link, highlighted by its own rule rather than NavLink's path match. */
function NavItemLink({ item, cls }: { item: NavItem; cls: string }) {
  const { pathname, search } = useLocation();
  const on = item.active(pathname, search);
  return (
    <Link to={item.to} className={`${cls} ${on ? 'active' : ''}`} aria-current={on ? 'page' : undefined}>
      {item.label}
      {item.badge && <span className="badge badge-green ml-1.5">{item.badge}</span>}
    </Link>
  );
}

/** The signed-in user's menu: Account, My scripts, Admin (admins only), Log out. */
function AccountMenu() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const buddyHidden = useBuddyHidden();
  const ref = useRef<HTMLDivElement>(null);
  const closeOn = navMenuKey(useLocation());

  useEffect(() => { setOpen(false); }, [closeOn]);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey); };
  }, [open]);

  if (!user) return null;
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        className="nav-link gap-2"
      >
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-surface-3 text-sm text-ink">
          <Icon name="user" />
        </span>
        <span className="hidden xl:inline max-w-[140px] truncate">{user.email.split('@')[0]}</span>
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true">
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>
      {open && (
        <div className="menu" role="menu">
          <div className="px-3 py-2 text-xs text-subtle truncate">{user.email}</div>
          {accountLinks(user.is_admin).map((l) => (
            <Link key={l.to} to={l.to} role="menuitem" className="menu-item"><Icon name={l.icon} /> {l.label}</Link>
          ))}
          {buddyHidden && (
            <button type="button" role="menuitem" className="menu-item" onClick={() => { setBuddyHidden(false); setOpen(false); }}>
              <Icon name="lightbulb" /> Show the Forge helper
            </button>
          )}
          <div className="my-1 border-t border-line" />
          <button type="button" role="menuitem" className="menu-item" onClick={logout}>Log out</button>
        </div>
      )}
    </div>
  );
}

export default function Navbar() {
  const { user, logout } = useAuth();
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();
  const halloween = useHalloween();
  const christmas = useChristmas();
  const buddyHidden = useBuddyHidden();

  // Any navigation closes the drawer — otherwise it stays over the page.
  const closeOn = navMenuKey(location);
  useEffect(() => { setMenuOpen(false); }, [closeOn]);

  return (
    <>
      <nav className="sticky top-0 z-50 border-b border-line bg-bg/85 backdrop-blur-xl">
        <div className="page flex h-14 items-center gap-3 sm:h-16">
          <Link to="/" className="brand-link flex items-center gap-2.5 min-w-0 mr-2" aria-label="RP Forge home">
            <span className="relative shrink-0">
              <BrandMark />
              {christmas && <SantaHat size={20} className="pointer-events-none absolute -left-2 -top-3 -rotate-[24deg]" />}
            </span>
            <span className="font-bold text-xl sm:text-[22px] tracking-tight font-display whitespace-nowrap">
              RP <span className="text-gradient">Forge</span>
            </span>
            {halloween && <Pumpkin size={24} glow className="-ml-0.5 shrink-0 -rotate-6" />}
            <span className="badge badge-neutral hidden xs:inline-flex">Beta</span>
          </Link>

          {/* Full nav from lg up; below that it lives in the drawer. Six links
              plus the balance and the account button overflow a 768 px bar. */}
          <div className="hidden lg:flex self-stretch items-stretch">
            <span className="my-auto mr-3 h-6 w-px bg-line-strong" aria-hidden="true" />
            {NAV_LINKS.map((l) => (
              <NavItemLink key={l.to} item={l} cls="nav-tab" />
            ))}
          </div>

          <div className="ml-auto flex items-center gap-2 min-w-0">
            {user ? (
              <>
                {/* Credit balance stays visible at every width. */}
                <UsageBadge compact />
                <div className="hidden lg:block"><AccountMenu /></div>
              </>
            ) : (
              <>
                <button onClick={() => setModalMode('login')} className="nav-link hidden sm:inline-flex">
                  Log in
                </button>
                <button onClick={() => setModalMode('register')} className="btn-primary btn-sm">
                  Sign up
                </button>
              </>
            )}

            <button
              type="button"
              onClick={() => setMenuOpen((v) => !v)}
              aria-label={menuOpen ? 'Close menu' : 'Open menu'}
              aria-expanded={menuOpen}
              aria-controls="mobile-nav"
              className="icon-btn lg:hidden text-lg"
            >
              {menuOpen ? <Icon name="close" /> : <Icon name="menu" />}
            </button>
          </div>
        </div>

        {menuOpen && (
          <div id="mobile-nav" className="lg:hidden border-t border-line bg-bg">
            <div className="page py-3 flex flex-col gap-1">
              {NAV_LINKS.map((l) => (
                <NavItemLink key={l.to} item={l} cls="mobile-nav-link" />
              ))}
              <div className="mt-2 pt-2 border-t border-line flex flex-col gap-1">
                {user ? (
                  <>
                    <span className="px-3 py-1 text-xs text-subtle truncate">{user.email}</span>
                    {accountLinks(user.is_admin).map((l) => {
                      const on = l.active(location.pathname, location.hash);
                      return (
                        <Link key={l.to} to={l.to} className={`mobile-nav-link ${on ? 'active' : ''}`} aria-current={on ? 'page' : undefined}>
                          {l.label}
                        </Link>
                      );
                    })}
                    <button onClick={() => { setMenuOpen(false); logout(); }} className="mobile-nav-link text-left">
                      Log out
                    </button>
                  </>
                ) : (
                  <button onClick={() => { setMenuOpen(false); setModalMode('login'); }} className="mobile-nav-link text-left">
                    Log in
                  </button>
                )}
                {buddyHidden && (
                  <button type="button" onClick={() => { setMenuOpen(false); setBuddyHidden(false); }} className="mobile-nav-link text-left">
                    Show the Forge helper
                  </button>
                )}
              </div>
            </div>
          </div>
        )}
      </nav>

      <AuthModal mode={modalMode} onClose={() => setModalMode(null)} onSwitchMode={setModalMode} />
    </>
  );
}
