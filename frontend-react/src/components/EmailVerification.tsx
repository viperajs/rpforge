import { useState } from 'react';
import { useAuth, type User } from '../lib/auth';
import { apiFetch } from '../lib/api';

export default function EmailVerification({ compact = false }: { compact?: boolean }) {
  const { token, user, refreshUser } = useAuth();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  if (!token || !user || (compact && user.email_verified === true)) return null;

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
    <section aria-label="Email verification" className="mx-auto max-w-6xl px-4 py-4">
      <div className="rounded-xl border border-white/10 bg-white/5 p-4 text-sm">
        <p className="font-semibold">{user.email_verified === true ? 'Email verified ✓' : user.email_verified === false ? 'Verify your email to generate content' : 'Check your email verification status'}</p>
        {user.email_verified !== true && <p className="mt-1 text-gray-400">Use the link sent to {user.email}. After opening it, check your status below.</p>}
        <div className="mt-3 flex flex-wrap gap-3">
          {user.email_verified !== true && <button type="button" disabled={busy} className="btn-primary disabled:opacity-50" onClick={() => void act(true)}>Resend verification email</button>}
          <button type="button" disabled={busy} className="btn-secondary disabled:opacity-50" onClick={() => void act(false)}>{busy ? 'Please wait…' : 'Check verification status'}</button>
        </div>
        <p role="status" className="mt-2 text-gray-300">{message}</p>
      </div>
    </section>
  );
}
