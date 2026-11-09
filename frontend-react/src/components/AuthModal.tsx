import Icon from './Icon';
import { useState, useEffect, FormEvent } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useAuth } from '../lib/auth';
import { useT } from '../lib/i18n';
import { useToast } from '../lib/toast';
import { useDialog } from '../lib/useDialog';
import { isPasswordValid, PASSWORD_MIN_LENGTH } from '../lib/password';
import { authErrorText } from '../lib/authErrors';
import { warmUpApi } from '../lib/api';
import GoogleButton, { GOOGLE_ENABLED } from './GoogleButton';
import PasswordInput from './PasswordInput';
import PasswordStrength from './PasswordStrength';

interface Props {
  mode: 'login' | 'register' | null;
  onClose: () => void;
  onSwitchMode: (mode: 'login' | 'register') => void;
  onSuccess?: () => void;
}

// Internal view: the parent only knows login/register/null; the forgot-password
// sub-view is managed locally so we don't have to widen the mode prop across all
// five call sites.
type View = 'login' | 'register' | 'forgot';

export default function AuthModal({ mode, onClose, onSwitchMode, onSuccess }: Props) {
  const t = useT();
  const { login, register, forgotPassword, loginWithGoogle } = useAuth();
  const { show } = useToast();
  const [view, setView] = useState<View>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [resetMsg, setResetMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (!mode) {
      setEmail('');
      setPassword('');
      setError('');
      setResetMsg('');
    } else {
      // Parent (re)opened the modal in login/register — sync the local view.
      setView(mode);
      setError('');
      setResetMsg('');
      // The visitor is about to authenticate anyway: wake the API while they type.
      warmUpApi();
    }
  }, [mode]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    if (view === 'register' && !isPasswordValid(password)) {
      setError(t('auth.pw.tooWeak'));
      return;
    }
    setBusy(true);
    const slowTimer = window.setTimeout(() => setSlow(true), 2500);
    try {
      if (view === 'login') {
        await login(email, password);
        show(t('auth.welcomeBack'), 'success');
      } else {
        await register(email, password);
        show(t('auth.welcomeCreated'), 'success');
      }
      onSuccess?.();
      onClose();
    } catch (err: any) {
      setError(authErrorText(err?.message, t));
    } finally {
      window.clearTimeout(slowTimer);
      setSlow(false);
      setBusy(false);
    }
  }

  async function handleGoogle(credential: string) {
    setBusy(true);
    setError('');
    const slowTimer = window.setTimeout(() => setSlow(true), 2500);
    try {
      await loginWithGoogle(credential);
      show(t('auth.googleWelcome'), 'success');
      onSuccess?.();
      onClose();
    } catch (err: any) {
      setError(authErrorText(err?.message, t));
    } finally {
      window.clearTimeout(slowTimer);
      setSlow(false);
      setBusy(false);
    }
  }

  async function handleForgot(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await forgotPassword(email);
    } catch {
      /* swallow — never reveal whether the email exists */
    } finally {
      // Always show the neutral message.
      setResetMsg(t('auth.resetSent'));
      setBusy(false);
    }
  }

  const canSubmit = !busy && (view !== 'register' || isPasswordValid(password));
  const boxRef = useDialog<HTMLDivElement>(!!mode, onClose);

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
            ref={boxRef}
            role="dialog"
            aria-modal="true"
            aria-label={view === 'register' ? 'Create account' : view === 'forgot' ? 'Reset password' : 'Sign in'}
          >
            <div className="flex justify-between items-center mb-6">
              <div>
                <h2 className="text-xl font-bold font-display">
                  {view === 'forgot'
                    ? t('auth.forgotTitle')
                    : view === 'login' ? t('auth.login') : t('auth.register')}
                </h2>
                <p className="text-[#71717a] text-xs mt-0.5">
                  {view === 'forgot'
                    ? t('auth.forgotSubtitle')
                    : view === 'login'
                      ? t('auth.loginSubtitle')
                      : t('auth.registerSubtitle')}
                </p>
              </div>
              <button
                onClick={onClose}
                aria-label={t('common.close')}
                className="text-[#71717a] hover:text-[#f0f0f5] text-xl leading-none"
              >
                <Icon name="close" />
              </button>
            </div>

            {view === 'forgot' ? (
              <form onSubmit={handleForgot} className="space-y-4">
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
                <button
                  type="submit"
                  disabled={busy}
                  className="btn-primary w-full justify-center"
                >
                  {busy ? '…' : t('auth.sendResetLink')}
                </button>
                {resetMsg && (
                  <p className="text-center text-xs text-emerald-400">{resetMsg}</p>
                )}
                <button
                  type="button"
                  onClick={() => { setView('login'); setResetMsg(''); }}
                  className="text-xs text-[#71717a] hover:text-[#f0f0f5] w-full text-center"
                >
                  {t('auth.backToLogin')}
                </button>
              </form>
            ) : (
              <>
                <div className="flex bg-[#13131a] rounded-lg p-1 mb-6 border border-white/[0.07]">
                  <button
                    type="button"
                    onClick={() => onSwitchMode('login')}
                    className={`flex-1 py-2 rounded-md text-sm font-semibold font-display transition-all ${
                      view === 'login'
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
                      view === 'register'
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
                      autoComplete="email"
                      className="input-dark"
                    />
                  </div>
                  <div>
                    <label className="field-label">{t('auth.password')}</label>
                    <PasswordInput
                      value={password}
                      onChange={setPassword}
                      required
                      autoComplete={view === 'register' ? 'new-password' : 'current-password'}
                      minLength={view === 'register' ? PASSWORD_MIN_LENGTH : undefined}
                    />
                    {view === 'register' && <PasswordStrength password={password} />}
                  </div>
                  <button
                    type="submit"
                    disabled={!canSubmit}
                    className="btn-primary w-full justify-center disabled:opacity-50"
                  >
                    {busy ? '…' : view === 'login' ? t('auth.login') : t('auth.register')}
                  </button>
                  {error && (
                    <p className="text-center text-xs text-red-400" role="alert">{error}</p>
                  )}
                  {view === 'login' && (
                    <button
                      type="button"
                      onClick={() => { setView('forgot'); setError(''); }}
                      className="text-xs text-[#71717a] hover:text-[#f0f0f5] w-full text-center"
                    >
                      {t('auth.forgot')}
                    </button>
                  )}
                </form>

                {slow && (
                  <p className="text-center text-xs text-[#71717a]" role="status">
                    {t('auth.wakingServer')}
                  </p>
                )}

                {GOOGLE_ENABLED && (
                  <>
                    <div className="flex items-center gap-3 my-4">
                      <span className="h-px flex-1 bg-white/[0.07]" />
                      <span className="text-xs text-[#71717a]">{t('auth.or')}</span>
                      <span className="h-px flex-1 bg-white/[0.07]" />
                    </div>
                    <GoogleButton onCredential={handleGoogle} />
                  </>
                )}
              </>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
