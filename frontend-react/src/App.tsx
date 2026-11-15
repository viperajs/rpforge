import { useEffect, useRef } from 'react';
import { Routes, Route, Navigate, useLocation } from 'react-router';
import { trackPage } from './lib/presence';
import { AuthProvider } from './lib/auth';
import { I18nProvider } from './lib/i18n';
import { ToastProvider } from './lib/toast';
import { RouteSeo } from './lib/seo';
import Layout from './components/Layout';
import Home from './pages/Home';
import Pricing from './pages/Pricing';
import ScriptForge from './pages/ScriptForge';
import Dashboard from './pages/Dashboard';
import Admin from './pages/Admin';
import Legal from './pages/Legal';
import ResetPassword from './pages/ResetPassword';
import Feedback from './pages/Feedback';
import EmailUpdates from './pages/EmailUpdates';
import Landing from './pages/Landing';
import ScriptChecker from './pages/ScriptChecker';
import NotFound from './pages/NotFound';
import { LANDING_PAGES } from './lib/landingPages';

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

export default function App() {
  return (
    <I18nProvider>
    <AuthProvider>
      <ToastProvider>
        <RouteSeo />
        <PageTracker />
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
            <Route path="/terms" element={<Legal page="terms" />} />
            <Route path="/refund-policy" element={<Legal page="refund" />} />
            <Route path="/privacy" element={<Legal page="privacy" />} />
            {/* The free Script Checker: public, no credits, prerendered like the landing pages. */}
            <Route path="/fivem-script-checker" element={<ScriptChecker />} />
            {/* Public SEO pages, prerendered at build time (prerender.ts). */}
            {LANDING_PAGES.map((p) => <Route key={p.path} path={p.path} element={<Landing page={p} />} />)}
            <Route path="*"             element={<NotFound />} />
          </Routes>
        </Layout>
      </ToastProvider>
    </AuthProvider>
    </I18nProvider>
  );
}
