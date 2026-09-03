import { useState, useEffect, FormEvent } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useAuth } from '../lib/auth';
import { useT } from '../lib/i18n';
import { useToast } from '../lib/toast';

interface Props {
  mode: 'login' | 'register' | null;
  onClose: () => void;
  onSwitchMode: (mode: 'login' | 'register') => void;
  onSuccess?: () => void;
}

export default function AuthModal({ mode, onClose, onSwitchMode, onSuccess }: Props) {
  const t = useT();
  const { login, register } = useAuth();
  const { show } = useToast();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!mode) {
      setEmail('');
      setPassword('');
      setError('');
    }
  }, [mode]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      if (mode === 'login') {
        await login(email, password);
        show('Welcome back!', 'success');
      } else {
        await register(email, password);
        show('Welcome to RP Forge!', 'success');
      }
      onSuccess?.();
      onClose();
    } catch (err: any) {
      setError(err?.message || 'Auth failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <AnimatePresence>
      {mode && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="modal-overlay"
          onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
        >
          <motion.div
            initial={{ opacity: 0, y: 24, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 24, scale: 0.96 }}
            transition={{ type: 'spring', damping: 24, stiffness: 260 }}
            className="modal-box"
          >
            <div className="flex justify-between items-center mb-6">
              <div>
                <h2 className="text-xl font-bold font-display">
                  {mode === 'login' ? t('auth.login') : t('auth.register')}
                </h2>
                <p className="text-[#71717a] text-xs mt-0.5">
                  {mode === 'login'
                    ? 'Welcome back to RP Forge'
                    : 'Create your account to buy credits'}
                </p>
              </div>
              <button
                onClick={onClose}
                className="text-[#71717a] hover:text-[#f0f0f5] text-xl leading-none"
              >
                ✕
              </button>
            </div>

            <div className="flex bg-[#13131a] rounded-lg p-1 mb-6 border border-white/[0.07]">
              <button
                type="button"
                onClick={() => onSwitchMode('login')}
                className={`flex-1 py-2 rounded-md text-sm font-semibold font-display transition-all ${
                  mode === 'login'
                    ? 'bg-[#0d0d13] text-[#f0f0f5]'
                    : 'text-[#71717a]'
                }`}
              >
                {t('auth.login')}
              </button>
              <button
                type="button"
                onClick={() => onSwitchMode('register')}
                className={`flex-1 py-2 rounded-md text-sm font-semibold font-display transition-all ${
                  mode === 'register'
                    ? 'bg-[#0d0d13] text-[#f0f0f5]'
                    : 'text-[#71717a]'
                }`}
              >
                {t('nav.signup')}
              </button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="field-label">{t('auth.email')}</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="input-dark"
                />
              </div>
              <div>
                <label className="field-label">{t('auth.password')}</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="input-dark"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="btn-primary w-full justify-center"
              >
                {busy ? '…' : mode === 'login' ? t('auth.login') : t('auth.register')}
              </button>
              {error && (
                <p className="text-center text-xs text-red-400">{error}</p>
              )}
            </form>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
