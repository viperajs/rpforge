import { useState, FormEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../lib/auth';
import { useT } from '../lib/i18n';
import { useToast } from '../lib/toast';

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
    if (pw !== confirm) { setError(t('auth.passwordsMismatch')); return; }
    setBusy(true);
    try {
      await resetPassword(token, pw);
      show(t('auth.resetDone'), 'success');
      nav('/');
    } catch (err: any) {
      setError(err?.message || t('auth.resetInvalid'));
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
            <input type="password" required value={pw} onChange={(e) => setPw(e.target.value)}
                   placeholder="••••••••" className="input-dark" />
          </div>
          <div>
            <label className="field-label">{t('auth.confirmPassword')}</label>
            <input type="password" required value={confirm} onChange={(e) => setConfirm(e.target.value)}
                   placeholder="••••••••" className="input-dark" />
          </div>
          <button type="submit" disabled={busy} className="btn-primary w-full justify-center">
            {busy ? '…' : t('auth.resetTitle')}
          </button>
          {error && <p className="text-center text-xs text-red-400">{error}</p>}
        </form>
      )}
    </div>
  );
}
