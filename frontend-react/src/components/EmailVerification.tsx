import { useState } from 'react';
import { useAuth, type User } from '../lib/auth';
import { apiFetch } from '../lib/api';

/** Shown only while the signed-in user's email is unverified: generating
 * needs a verified email (and verifying grants the signup credit). */
export default function EmailVerification() {
  const { token, user, refreshUser } = useAuth();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  if (!token || !user || user.email_verified === true) return null;

  async function act(resend: boolean) {
    setBusy(true);
    setMessage('');
    try {
      if (resend) {
        const result = await apiFetch<{ email_verified: boolean }>('/auth/resend-verification', { method: 'POST' });
        setMessage(result.email_verified ? 'Your email is already verified.' : 'Verification email sent. Check your inbox and spam folder.');
      } else {
        const me = await apiFetch<User>('/auth/me');
        setMessage(me.email_verified === true ? 'Your email is verified.' : me.email_verified === false
          ? 'Your email is still unverified. Open the link in your verification email.'
          : 'Verification status is unavailable. Please try again later.');
      }
      await refreshUser();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not check verification. Try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label="Email verification" className="page py-3">
      <div className="notice notice-accent flex-col sm:flex-row sm:items-center">
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-ink">
            {user.email_verified === false ? 'Verify your email to start generating' : 'Check your email verification status'}
          </p>
          <p className="mt-0.5 text-muted">Open the link we sent to {user.email}, then check your status here.</p>
          {message && <p role="status" className="mt-1 text-ink">{message}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy} className="btn-primary btn-sm" onClick={() => void act(true)}>Resend email</button>
          <button type="button" disabled={busy} className="btn-outline btn-sm" onClick={() => void act(false)}>{busy ? 'Please wait…' : 'Check status'}</button>
        </div>
      </div>
    </section>
  );
}
