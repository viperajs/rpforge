import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router';
import Spinner from '../components/Spinner';
import { actsOnLoad, emailLink, firstView, forgetLeadKey } from '../lib/leads';
import { stopAccountEmails } from '../lib/accountEmailsApi';
import { confirmLead, unsubscribeLead } from '../lib/leadsApi';

type View = 'ask' | 'working' | 'confirmed' | 'unsubscribed' | 'stopped' | 'invalid' | 'error';

/** /email-updates?confirm=… (the double opt-in link), ?unsubscribe=… (the link in
 * every lead email) or ?stop=… (the link in every account email). No login: the token is the only key. Like the
 * survey page, the token moves from the address bar into this history entry's
 * state before anything else loads, so no page view or copied URL carries it,
 * and it goes to the backend in a POST body, never a URL.
 *
 * An unsubscribe or stop link does its work as the page opens. A confirmation
 * link waits for its button (lib/leads.ts actsOnLoad): opened by a mail
 * scanner that runs the page, it had subscribed the address unasked. */
export default function EmailUpdates() {
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const [link] = useState(() => emailLink(params, location.state));
  const [view, setView] = useState<View>(firstView(link));

  useEffect(() => {
    if (link && params.has(link.action)) {
      navigate(location.pathname, { replace: true, state: { [link.action]: link.token } });
    }
  }, []);

  const failed = (err: any): View => (err?.status === 400 || err?.status === 422 ? 'invalid' : 'error');

  // on load: the links that unsubscribe, never the one that subscribes
  useEffect(() => {
    if (!link || !actsOnLoad(link.action)) return;
    let live = true;
    const run = link.action === 'stop'
      ? stopAccountEmails(link.token).then(() => 'stopped' as const)
      : unsubscribeLead(link.token).then(() => {
        try { forgetLeadKey(window.localStorage); } catch { /* blocked storage */ }
        return 'unsubscribed' as const;
      });
    run.then((v) => { if (live) setView(v); })
      .catch((err) => { if (live) setView(failed(err)); });
    return () => { live = false; };
  }, [link]);

  // on the button: the confirmation
  const confirm = () => {
    if (!link || view !== 'ask') return;
    setView('working');
    confirmLead(link.token).then(() => setView('confirmed')).catch((err) => setView(failed(err)));
  };

  const text: Record<View, { title: string; body: string }> = {
    ask: { title: 'Confirm your subscription', body: 'Press the button to get RPForge updates at this address. Every email has a link to unsubscribe.' },
    working: { title: 'One moment…', body: '' },
    confirmed: { title: 'You’re subscribed', body: 'You’ll get RPForge updates at this address. Every email has a link to unsubscribe.' },
    unsubscribed: { title: 'You’re unsubscribed', body: 'We won’t send you any more updates.' },
    stopped: {
      title: 'You won’t get emails about your account',
      body: 'We’ve also stopped our email updates to this address. Emails about signing in, your password and your card payments still arrive. You can turn these back on in your account.',
    },
    invalid: {
      title: 'This link doesn’t work',
      body: link?.action === 'confirm'
        ? 'It may have expired (confirmation links last 7 days) or been copied only in part. Send the form again to get a new one.'
        : 'It may have been copied only in part. Open it again from the email.',
    },
    error: { title: 'Something went wrong', body: 'We couldn’t reach the server. Try the link again in a minute.' },
  };

  return (
    <div className="page-narrow py-24 text-center">
      {view === 'working' && <div className="mx-auto mb-4 flex justify-center"><Spinner size={28} /></div>}
      <h1 className="h-section">{text[view].title}</h1>
      {text[view].body && <p className="lead mt-3">{text[view].body}</p>}
      {view === 'ask' && (
        <div className="mt-8">
          <button type="button" className="btn-primary" onClick={confirm}>Confirm subscription</button>
        </div>
      )}
      <div className="mt-8">
        <Link to="/" className="btn-outline">Go to RP Forge</Link>
      </div>
    </div>
  );
}
