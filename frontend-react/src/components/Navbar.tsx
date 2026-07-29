import { NavLink, Link, useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useAuth } from '../lib/auth';
import { useGeneration } from '../lib/generation';
import { useState } from 'react';
import AuthModal from './AuthModal';
import UsageBadge from './UsageBadge';

export default function Navbar() {
  const { user, logout } = useAuth();
  const { isGenerating } = useGeneration();
  const [modalMode, setModalMode] = useState<'login' | 'register' | null>(null);
  const location = useLocation();

  const navCls = ({ isActive }: { isActive: boolean }) =>
    `nav-link ${isActive ? 'active' : ''}`;

  return (
    <>
      <motion.nav
        initial={{ y: -20, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        transition={{ duration: 0.4 }}
        className="sticky top-0 z-50 border-b border-white/[0.07] bg-[#07070b]/80 backdrop-blur-xl"
      >
        <div className="max-w-6xl mx-auto px-5 py-3.5 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5">
            <span className="font-black text-xl tracking-tight text-gradient font-display">
              RP Forge
            </span>
            <span className="badge badge-amber">BETA</span>
          </Link>

          <div className="hidden sm:flex items-center gap-0.5">
            <NavLink to="/" end className={navCls}>Home</NavLink>
            <NavLink to="/pricing" className={navCls}>Pricing</NavLink>
            <NavLink to="/generator" className={navCls}>Prompt Builder</NavLink>
            <NavLink to="/scriptforge" className={navCls}>ScriptForge</NavLink>
            <NavLink to="/dashboard" className={navCls}>Dashboard</NavLink>
            {user?.is_admin && (
              <NavLink to="/admin" className={navCls}>Admin</NavLink>
            )}
          </div>

          <div className="flex items-center gap-2">
            {isGenerating && (
              <Link
                to="/scriptforge"
                title="A ScriptForge generation is still running — click to view"
                className="flex items-center gap-1.5 text-xs font-semibold text-amber-400 bg-amber-500/10 border border-amber-500/25 rounded-full px-3 py-1.5"
              >
                <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse" />
                Generating…
              </Link>
            )}
            {user ? (
              <>
                <UsageBadge compact />
                <Link to="/dashboard" className="nav-link hidden sm:inline-flex">
                  {user.email.split('@')[0]}
                </Link>
                <button onClick={logout} className="btn-ghost text-sm">Log Out</button>
              </>
            ) : (
              <>
                <button onClick={() => setModalMode('login')} className="btn-ghost text-sm">
                  Log In
                </button>
                <button
                  onClick={() => setModalMode('register')}
                  className="btn-primary text-sm py-2 px-4"
                >
                  Sign Up
                </button>
              </>
            )}
          </div>
        </div>
      </motion.nav>

      <AuthModal
        mode={modalMode}
        onClose={() => setModalMode(null)}
        onSwitchMode={setModalMode}
      />
      {/* use `location` so TS is happy about the unused import when building */}
      <span data-path={location.pathname} className="hidden" />
    </>
  );
}
