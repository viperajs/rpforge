import { useState, FormEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../lib/auth';
import { useT } from '../lib/i18n';
import { useToast } from '../lib/toast';
import { isPasswordValid, PASSWORD_MIN_LENGTH } from '../lib/password';
import { authErrorText } from '../lib/authErrors';
import PasswordInput from '../components/PasswordInput';
import PasswordStrength from '../components/PasswordStrength';

export default function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get('token') || '';
  const { resetPassword } = useAuth();
  const t = useT();
  const { show } = useToast();
  const nav = useNavigate();
  const [pw, setPw] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    if (!isPasswordValid(pw)) { setError(t('auth.pw.tooWeak')); return; }
    if (pw !== confirm) { setError(t('auth.passwordsMismatch')); return; }
    setBusy(true);
    try {
      await resetPassword(token, pw);
      show(t('auth.resetDone'), 'success');
      nav('/');
    } catch (err: any) {
      setError(authErrorText(err?.message, t) || t('auth.resetInvalid'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-md mx-auto mt-16 px-4">
      <h1 className="text-2xl font-bold font-display mb-6">{t('auth.resetTitle')}</h1>
      {!token ? (
        <p className="text-red-400 text-sm">{t('auth.resetInvalid')}</p>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="field-label">{t('auth.newPassword')}</label>
            <PasswordInput
              value={pw}
              onChange={setPw}
              required
              autoComplete="new-password"
              minLength={PASSWORD_MIN_LENGTH}
            />
            <PasswordStrength password={pw} />
          </div>
          <div>
            <label className="field-label">{t('auth.confirmPassword')}</label>
            <PasswordInput
              value={confirm}
              onChange={setConfirm}
              required
              autoComplete="new-password"
            />
          </div>
          <button
            type="submit"
            disabled={busy || !isPasswordValid(pw)}
            className="btn-primary w-full justify-center disabled:opacity-50"
          >
            {busy ? '…' : t('auth.resetTitle')}
          </button>
          {error && <p className="text-center text-xs text-red-400" role="alert">{error}</p>}
        </form>
      )}
    </div>
  );
}
