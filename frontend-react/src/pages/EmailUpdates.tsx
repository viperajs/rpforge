import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import Spinner from '../components/Spinner';
import { emailLink, forgetLeadKey } from '../lib/leads';
import { stopAccountEmails } from '../lib/accountEmailsApi';
import { confirmLead, unsubscribeLead } from '../lib/leadsApi';

type View = 'working' | 'confirmed' | 'unsubscribed' | 'stopped' | 'invalid' | 'error';

/** /email-updates?confirm=… (the double opt-in link), ?unsubscribe=… (the link in
 * every lead email) or ?stop=… (the link in every account email). No login: the token is the only key. Like the
 * survey page, the token moves from the address bar into this history entry's
 * state before anything else loads, so no page view or copied URL carries it,
 * and it goes to the backend in a POST body, never a URL. */
export default function EmailUpdates() {
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const [link] = useState(() => emailLink(params, location.state));
  const [view, setView] = useState<View>(link ? 'working' : 'invalid');

  useEffect(() => {
    if (link && params.has(link.action)) {
      navigate(location.pathname, { replace: true, state: { [link.action]: link.token } });
    }
  }, []);

  useEffect(() => {
    if (!link) return;
    let live = true;
    const run = link.action === 'confirm'
      ? confirmLead(link.token).then(() => 'confirmed' as const)
      : link.action === 'stop'
        ? stopAccountEmails(link.token).then(() => 'stopped' as const)
        : unsubscribeLead(link.token).then(() => {
          try { forgetLeadKey(window.localStorage); } catch { /* blocked storage */ }
          return 'unsubscribed' as const;
        });
    run.then((v) => { if (live) setView(v); })
      .catch((err) => { if (live) setView(err?.status === 400 || err?.status === 422 ? 'invalid' : 'error'); });
    return () => { live = false; };
  }, [link]);

  const text: Record<View, { title: string; body: string }> = {
    working: { title: 'One moment…', body: '' },
    confirmed: { title: 'You’re subscribed', body: 'You’ll get RPForge updates at this address. Every email has a link to unsubscribe.' },
    unsubscribed: { title: 'You’re unsubscribed', body: 'We won’t send you any more updates.' },
    stopped: {
      title: 'You won’t get emails about your account',
      body: 'We’ve also stopped our email updates to this address. Emails about signing in, your password and your payments still arrive. You can turn these back on in your account.',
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
      <div className="mt-8">
        <Link to="/" className="btn-outline">Go to RP Forge</Link>
      </div>
    </div>
  );
}
