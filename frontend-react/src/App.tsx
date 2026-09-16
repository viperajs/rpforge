import { Routes, Route } from 'react-router-dom';
import { AuthProvider } from './lib/auth';
import { I18nProvider } from './lib/i18n';
import { ToastProvider } from './lib/toast';
import { GenerationProvider } from './lib/generation';
import { RouteSeo } from './lib/seo';
import Layout from './components/Layout';
import Home from './pages/Home';
import Pricing from './pages/Pricing';
import Generator from './pages/Generator';
import ScriptForge from './pages/ScriptForge';
import Dashboard from './pages/Dashboard';
import Admin from './pages/Admin';
import Legal from './pages/Legal';
import Blog from './pages/Blog';
import ResetPassword from './pages/ResetPassword';

export default function App() {
  return (
    <I18nProvider>
    <AuthProvider>
      <ToastProvider>
        <GenerationProvider>
        <RouteSeo />
        <Layout>
          <Routes>
            <Route path="/"             element={<Home />} />
            <Route path="/pricing"      element={<Pricing />} />
            <Route path="/generator"    element={<Generator />} />
            <Route path="/scriptforge"  element={<ScriptForge />} />
            <Route path="/dashboard"    element={<Dashboard />} />
            <Route path="/admin"        element={<Admin />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/blog"        element={<Blog />} />
            <Route path="/blog/:slug"  element={<Blog />} />
            <Route path="/terms" element={<Legal page="terms" />} />
            <Route path="/refund-policy" element={<Legal page="refund" />} />
            <Route path="/privacy" element={<Legal page="privacy" />} />
            <Route path="*"             element={<Home />} />
          </Routes>
        </Layout>
        </GenerationProvider>
      </ToastProvider>
    </AuthProvider>
    </I18nProvider>
  );
}
