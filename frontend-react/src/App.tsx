import { useEffect, useRef } from 'react';
import { Routes, Route, Navigate, useLocation } from 'react-router';
import { trackPage } from './lib/presence';
import { AuthProvider, useAuth } from './lib/auth';
import { onAccountBanned } from './lib/api';
import { ACCOUNT_SUSPENDED_TEXT } from './lib/antiFarming';
import { I18nProvider } from './lib/i18n';
import { ToastProvider, useToast } from './lib/toast';
import { RouteSeo } from './lib/seo';
import Layout from './components/Layout';
import CookieConsent from './components/CookieConsent';
import Home from './pages/Home';
import Pricing from './pages/Pricing';
import ScriptForge from './pages/ScriptForge';
import Dashboard from './pages/Dashboard';
import Admin from './pages/Admin';
import Legal from './pages/Legal';
import ResetPassword from './pages/ResetPassword';
import Feedback from './pages/Feedback';
import EmailUpdates from './pages/EmailUpdates';
import VerifyEmail from './pages/VerifyEmail';
import PayCrypto from './pages/PayCrypto';
import Guide from './pages/Guide';
import Landing from './pages/Landing';
import ScriptChecker from './pages/ScriptChecker';
import CheckerEditor from './pages/CheckerEditor';
import HandlingTuner from './pages/HandlingTuner';
import NotFound from './pages/NotFound';
import { LANDING_PAGES } from './lib/landingPages';
import { GUIDE_PAGES } from './lib/guidePages';

/** Starts a new journey step on every page change (lib/presence.ts). The first
 * page is already covered by startPresence's opening heartbeat. */
function PageTracker() {
  const { pathname } = useLocation();
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    trackPage();
  }, [pathname]);
  return null;
}

/** A banned account (an admin's ban: every signed-in route answers 403
 * account_banned) is signed out at its first request, with a word why. A
 * sign-in attempt that is refused says so in its own form instead. */
function BannedWatcher() {
  const { logout } = useAuth();
  const { show } = useToast();
  useEffect(() => onAccountBanned(() => {
    let signedIn = false;
    try { signedIn = Boolean(localStorage.getItem('rpforge_token')); } catch { /* storage is unavailable */ }
    if (!signedIn) return;
    logout();
    show(ACCOUNT_SUSPENDED_TEXT, 'error');
  }), [logout, show]);
  return null;
}

export default function App() {
  return (
    <I18nProvider>
    <AuthProvider>
      <ToastProvider>
        <RouteSeo />
        <PageTracker />
        <BannedWatcher />
        <CookieConsent />
        <Layout>
          <Routes>
            <Route path="/"             element={<Home />} />
            <Route path="/pricing"      element={<Pricing />} />
            <Route path="/generator"    element={<Navigate to="/scriptforge" replace />} />
            <Route path="/scriptforge"  element={<ScriptForge />} />
            {/* The converter lives inside the ScriptForge chat (Convert mode). */}
            <Route path="/converter"    element={<Navigate to="/scriptforge?mode=convert" replace />} />
            <Route path="/fix"          element={<Navigate to="/scriptforge?mode=fix" replace />} />
            <Route path="/dashboard"    element={<Dashboard />} />
            <Route path="/admin"        element={<Admin />} />
            {/* Admin → Abuse has an address of its own (the abuse guard's emails link to it). */}
            <Route path="/admin/abuse"  element={<Navigate to="/admin?tab=abuse" replace />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/feedback" element={<Feedback />} />
            <Route path="/email-updates" element={<EmailUpdates />} />
            <Route path="/verify-email" element={<VerifyEmail />} />
            {/* Paying for a pack with USDC on Base: signed-in only, the one page that shows the address. */}
            <Route path="/pay-crypto" element={<PayCrypto />} />
            <Route path="/terms" element={<Legal page="terms" />} />
            <Route path="/refund-policy" element={<Legal page="refund" />} />
            <Route path="/privacy" element={<Legal page="privacy" />} />
            {/* The free Script Checker: public, no credits, prerendered like the landing pages. */}
            <Route path="/fivem-script-checker" element={<ScriptChecker />} />
            {/* The same checker from VS Code, Cursor and Claude Code: how to install the clients. */}
            <Route path="/fivem-script-checker-editor" element={<CheckerEditor />} />
            {/* The Handling Tuner: a free handling.meta check, and a paid tune of one vehicle. */}
            <Route path="/fivem-handling-tuner" element={<HandlingTuner />} />
            {/* Public SEO pages, prerendered at build time (prerender.ts). */}
            {LANDING_PAGES.map((p) => <Route key={p.path} path={p.path} element={<Landing page={p} />} />)}
            {/* Public guides, prerendered the same way (lib/guidePages.ts). */}
            {GUIDE_PAGES.map((p) => <Route key={p.path} path={p.path} element={<Guide page={p} />} />)}
            <Route path="*"             element={<NotFound />} />
          </Routes>
        </Layout>
      </ToastProvider>
    </AuthProvider>
    </I18nProvider>
  );
}
