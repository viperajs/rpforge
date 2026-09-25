import { Routes, Route, Navigate } from 'react-router-dom';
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

export default function App() {
  return (
    <I18nProvider>
    <AuthProvider>
      <ToastProvider>
        <RouteSeo />
        <Layout>
          <Routes>
            <Route path="/"             element={<Home />} />
            <Route path="/pricing"      element={<Pricing />} />
            <Route path="/generator"    element={<Navigate to="/scriptforge" replace />} />
            <Route path="/scriptforge"  element={<ScriptForge />} />
            <Route path="/dashboard"    element={<Dashboard />} />
            <Route path="/admin"        element={<Admin />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/terms" element={<Legal page="terms" />} />
            <Route path="/refund-policy" element={<Legal page="refund" />} />
            <Route path="/privacy" element={<Legal page="privacy" />} />
            <Route path="*"             element={<Home />} />
          </Routes>
        </Layout>
      </ToastProvider>
    </AuthProvider>
    </I18nProvider>
  );
}
