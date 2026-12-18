import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router';
import Spinner from '../components/Spinner';
import { apiFetch } from '../lib/api';
import { ACCOUNT_SUSPENDED_TEXT, isAccountBanned, verifyResultText, type VerifyResult } from '../lib/antiFarming';
import { useAuth } from '../lib/auth';
import { notifyCreditsChanged } from '../lib/credits';
import { deviceHeaders } from '../lib/device';
import { metaTrack } from '../lib/metaTracking';

type View = 'ready' | 'working' | 'verified' | 'invalid' | 'suspended' | 'error';

/** /verify-email?token=… — where the verification email's link lands
 * (backend email_sender.verification_link). Like the reset and email-update
 * links, the token moves from the address bar into this history entry's state
 * at once, and goes to the API in a POST body. Opening the page changes
 * nothing: a mail scanner opens every link in a message, so verifying takes
 * the button. Its request carries this browser's device id (lib/device.ts),
 * which the one-free-credit-per-device rule reads; the answer says whether the
 * credit was added or withheld, in the server's own words. */
export default function VerifyEmail() {
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { token: signedIn, refreshUser } = useAuth();
  const [token] = useState<string>(() => params.get('token')
    || (location.state as { token?: string } | null)?.token || '');
  const [view, setView] = useState<View>(token ? 'ready' : 'invalid');
  const [result, setResult] = useState<VerifyResult | null>(null);

  useEffect(() => {
    if (params.has('token')) navigate(location.pathname, { replace: true, state: { token } });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function confirm() {
    setView('working');
    try {
      const out = await apiFetch<VerifyResult>('/auth/verify', {
        method: 'POST',
        headers: deviceHeaders(),
        body: JSON.stringify({ token }),
      });
      setResult(out);
      setView('verified');
      // The account's registration is complete (the free credit's moment):
      // the Meta Pixel's CompleteRegistration, with consent only, once — the
      // server says `newly_verified` only to the request that verified it.
      if (out.newly_verified) metaTrack('CompleteRegistration', { content_name: 'email', status: true });
      if (signedIn) {
        void refreshUser();
        notifyCreditsChanged();
      }
    } catch (err: any) {
      if (isAccountBanned(err?.status, err?.body)) setView('suspended');
      else setView(err?.status === 400 || err?.status === 422 ? 'invalid' : 'error');
    }
  }

  const credit = result ? verifyResultText(result) : '';

  return (
    <div className="page-narrow py-24 text-center">
      {(view === 'ready' || view === 'working') && (
        <>
          <h1 className="h-section">Confirm your email</h1>
          <p className="lead mt-3">One more step: press the button to confirm this address for RP Forge.</p>
          <div className="mt-8 flex justify-center">
            <button type="button" className="btn-primary btn-lg" disabled={view === 'working'} onClick={() => void confirm()}>
              {view === 'working' ? <><Spinner size={16} /> Confirming…</> : 'Confirm my email'}
            </button>
          </div>
        </>
      )}
      {view === 'verified' && (
        <>
          <h1 className="h-section">Email verified ✓</h1>
          {credit && <p className="lead mt-3" role="status">{credit}</p>}
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            {result?.bonus_withheld && <Link to="/pricing" className="btn-primary">Buy credits</Link>}
            <Link to={signedIn ? '/scriptforge' : '/'} className={result?.bonus_withheld ? 'btn-outline' : 'btn-primary'}>
              {signedIn ? 'Open ScriptForge' : 'Go to RP Forge and sign in'}
            </Link>
          </div>
        </>
      )}
      {view === 'invalid' && (
        <>
          <h1 className="h-section">This link doesn’t work</h1>
          <p className="lead mt-3">It may have expired (verification links last 24 hours) or been copied only in part. Sign in and press “Resend email” for a new one.</p>
          <div className="mt-8"><Link to="/" className="btn-outline">Go to RP Forge</Link></div>
        </>
      )}
      {view === 'suspended' && (
        <>
          <h1 className="h-section">{ACCOUNT_SUSPENDED_TEXT}</h1>
          <div className="mt-8"><Link to="/" className="btn-outline">Go to RP Forge</Link></div>
        </>
      )}
      {view === 'error' && (
        <>
          <h1 className="h-section">Something went wrong</h1>
          <p className="lead mt-3">We couldn’t reach the server. Try again in a minute.</p>
          <div className="mt-8 flex justify-center">
            <button type="button" className="btn-outline" onClick={() => void confirm()}>Try again</button>
          </div>
        </>
      )}
    </div>
  );
}
