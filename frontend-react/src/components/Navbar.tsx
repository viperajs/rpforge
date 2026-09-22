import Icon from './Icon';
import { NavLink, Link, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '../lib/auth';
import { useGeneration } from '../lib/generation';
import { useEffect, useState } from 'react';
import AuthModal from './AuthModal';
import UsageBadge from './UsageBadge';
import LangToggle from './LangToggle';
import { useT } from '../lib/i18n';

const LINKS: { to: string; key: string; end?: boolean; adminOnly?: boolean }[] = [
  { to: '/', key: 'nav.home', end: true },
  { to: '/pricing', key: 'nav.pricing' },
  { to: '/generator', key: 'nav.promptBuilder' },
  { to: '/scriptforge', key: 'nav.scriptforge' },
  { to: '/dashboard', key: 'nav.dashboard' },
  { to: '/admin', key: 'nav.admin', adminOnly: true },
];

export default function Navbar() {
  const { user, logout } = useAuth();
  const { isGenerating } = useGeneration();
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();
  const t = useT();

  // Route change closes the drawer — otherwise it stays over the new page.
  useEffect(() => { setMenuOpen(false); }, [location.pathname]);

  const navCls = ({ isActive }: { isActive: boolean }) =>
    `nav-link ${isActive ? 'active' : ''}`;
  const mobileCls = ({ isActive }: { isActive: boolean }) =>
    `mobile-nav-link ${isActive ? 'active' : ''}`;

  const links = LINKS.filter((l) => !l.adminOnly || user?.is_admin);

  return (
    <>
      <motion.nav
        initial={{ y: -20, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        transition={{ duration: 0.4 }}
        className="sticky top-0 z-50 border-b border-white/[0.07] bg-[#07070b]/80 backdrop-blur-xl"
      >
        <div className="max-w-6xl mx-auto px-4 sm:px-5 py-3 sm:py-3.5 flex items-center justify-between gap-2">
          <Link to="/" className="brand-link flex items-center gap-2 min-w-0">
            <span className="font-black text-lg sm:text-xl tracking-tight text-gradient font-display whitespace-nowrap">
              RP Forge
            </span>
            <span className="badge badge-amber hidden xs:inline-block">BETA</span>
          </Link>

          {/* Full nav from md up; below that it lives in the drawer. */}
          <div className="hidden md:flex items-center gap-0.5">
            {links.map((l) => (
              <NavLink key={l.to} to={l.to} end={l.end} className={navCls}>
                {t(l.key)}
              </NavLink>
            ))}
          </div>

          <div className="flex items-center gap-2 min-w-0">
            {isGenerating && (
              <Link
                to="/scriptforge"
                title="A ScriptForge generation is still running — click to view"
                className="flex items-center gap-1.5 text-xs font-semibold text-amber-400 bg-amber-500/10 border border-amber-500/25 rounded-full px-2.5 sm:px-3 py-1.5"
              >
                <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse flex-shrink-0" />
                <span className="hidden sm:inline">{t('nav.generating')}</span>
              </Link>
            )}
            {user ? (
              <>
                {/* Credit balance stays visible at every width. */}
                <UsageBadge compact />
                <Link to="/dashboard" className="nav-link hidden lg:inline-flex">
                  {user.email.split('@')[0]}
                </Link>
                <button onClick={logout} className="btn-ghost text-sm hidden md:inline-flex">
                  {t('nav.logout')}
                </button>
              </>
            ) : (
              <>
                <button
                  onClick={() => setModalMode('login')}
                  className="btn-ghost text-sm hidden sm:inline-flex"
                >
                  {t('nav.login')}
                </button>
                <button
                  onClick={() => setModalMode('register')}
                  className="btn-primary text-sm py-2 px-4"
                >
                  {t('nav.signup')}
                </button>
              </>
            )}

            <LangToggle className="hidden sm:inline-flex" />

            <button
              type="button"
              onClick={() => setMenuOpen((v) => !v)}
              aria-label={menuOpen ? t('nav.closeMenu') : t('nav.openMenu')}
              aria-expanded={menuOpen}
              aria-controls="mobile-nav"
              className="icon-btn md:hidden border border-white/[0.12]"
            >
              <span className="text-lg leading-none">{menuOpen ? <Icon name="close" /> : <Icon name="menu" />}</span>
            </button>
          </div>
        </div>

        <AnimatePresence>
          {menuOpen && (
            <motion.div
              id="mobile-nav"
              key="mobile-nav"
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.18 }}
              className="md:hidden overflow-hidden border-t border-white/[0.07] bg-[#07070b]/95"
            >
              <div className="px-4 py-3 flex flex-col gap-1">
                {links.map((l) => (
                  <NavLink key={l.to} to={l.to} end={l.end} className={mobileCls}>
                    {t(l.key)}
                  </NavLink>
                ))}
                <div className="mt-2 pt-2 border-t border-white/[0.07] flex flex-col gap-1">
                  {user ? (
                    <>
                      <span className="mobile-nav-link text-gray-500">{user.email}</span>
                      <button
                        onClick={() => { setMenuOpen(false); logout(); }}
                        className="mobile-nav-link text-left"
                      >
                        {t('nav.logout')}
                      </button>
                    </>
                  ) : (
                    <button
                      onClick={() => { setMenuOpen(false); setModalMode('login'); }}
                      className="mobile-nav-link text-left"
                    >
                      {t('nav.login')}
                    </button>
                  )}
                  <div className="sm:hidden pt-1">
                    <LangToggle />
                  </div>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </motion.nav>

      <AuthModal
        mode={modalMode}
        onClose={() => setModalMode(null)}
        onSwitchMode={setModalMode}
      />
    </>
  );
}
