import { useState, type FormEvent } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '../lib/auth';
import { isEmail, LEAD_CONSENT_TEXT, leadThanks, saveLeadKey } from '../lib/leads';
import { submitLead } from '../lib/leadsApi';
import { trackEvent } from '../lib/presence';

/** The email form for visitors who aren't signed in (backend leads.py). The
 * consent box starts unticked and its text is exactly LEAD_CONSENT_TEXT;
 * without it the address is kept for our own funnel numbers and never
 * emailed. With it, a confirmation link is emailed first (double opt-in). */
export default function LeadCapture({ className = '' }: { className?: string }) {
  const { token } = useAuth();
  const { pathname } = useLocation();
  const [email, setEmail] = useState('');
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState('');

  if (token) return null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!isEmail(email)) { setError('Enter a valid email address.'); return; }
    setBusy(true);
    setError('');
    try {
      const r = await submitLead(email, consent, pathname);
      let store: Storage | null = null;
      try { store = window.localStorage; } catch { /* blocked storage */ }
      saveLeadKey(store, r.key);
      trackEvent('action', consent ? 'Email form: updates' : 'Email form: no updates');
      setDone(leadThanks(consent));
    } catch (err: any) {
      // Our own messages only (a 400/409/429 sentence), never the address.
      setError(err?.status === 429 ? 'Too many tries from this network. Try again later.'
        : err?.status === 409 ? 'This page is out of date. Reload it and try again.'
          : 'Could not save your email. Check it and try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={`card ${className}`} aria-labelledby="lead-capture-title">
      <h2 id="lead-capture-title" className="h-card">Not ready to start yet?</h2>
      <p className="mt-1 text-sm text-muted">Leave your email. We only send updates if you tick the box below.</p>
      {done ? (
        <p role="status" className="notice notice-ok mt-4">{done}</p>
      ) : (
        <form className="mt-4 flex flex-col gap-3" onSubmit={submit} noValidate>
          <div className="flex flex-col gap-2 sm:flex-row">
            <label htmlFor="lead-email" className="sr-only">Email address</label>
            <input id="lead-email" type="email" autoComplete="email" inputMode="email" required
              value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com"
              className="input-dark flex-1" disabled={busy} />
            <button type="submit" className="btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Send'}</button>
          </div>
          <div className="flex items-start gap-3">
            <input id="lead-consent" type="checkbox" checked={consent} disabled={busy}
              onChange={(e) => setConsent(e.target.checked)} className="mt-0.5 h-5 w-5 shrink-0 accent-amber-500" />
            <label htmlFor="lead-consent" className="text-sm text-muted">{LEAD_CONSENT_TEXT}</label>
          </div>
          {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
          <p className="text-xs text-subtle">
            How we handle your address: <Link to="/privacy" className="link">Privacy Policy</Link>.
          </p>
        </form>
      )}
    </section>
  );
}
