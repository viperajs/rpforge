import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router';
import { bannerLead, CATEGORY_TEXT, type Category } from '../lib/consent';
import { acceptAll, closeCookieSettings, rejectAll, saveChoices, startTracking, useConsent } from '../lib/cookieConsent';
import { metaTrack } from '../lib/metaTracking';

/** The cookie choice for the whole site (lib/cookieConsent.ts): reads the
 * choice, asks the server once whether Meta is on, sends the Pixel's
 * PageView on every route (held until the visitor chooses, dropped if they
 * say no), and shows the banner while there is a choice to make. "Accept
 * all" and "Reject all" are the same size and weight; "Choose" sets each
 * category on its own. Renders nothing in the prerendered HTML. */
export default function CookieConsent() {
  const { pathname } = useLocation();
  const view = useConsent();
  const [choosing, setChoosing] = useState(false);
  const [draft, setDraft] = useState<Partial<Record<Category, boolean>>>({});
  useEffect(() => { startTracking(); }, []);
  useEffect(() => { metaTrack('PageView'); }, [pathname]);
  // A reopened banner shows the current choice to change.
  useEffect(() => {
    if (!view.bannerOpen) { setChoosing(false); return; }
    if (view.reopened) setChoosing(true);
    setDraft({ analytics: view.state.analytics === true, marketing: view.state.marketing === true });
  }, [view.bannerOpen, view.reopened, view.state.analytics, view.state.marketing]);
  if (!view.bannerOpen) return null;
  return (
    <section className="consent-banner" aria-label="Cookie choice">
      <div className="consent-head">
        <h2 className="consent-title">Cookies</h2>
        {view.reopened && (
          <button type="button" className="consent-close" aria-label="Close cookie settings" onClick={() => closeCookieSettings()}>×</button>
        )}
      </div>
      <p className="consent-text">{bannerLead(view.offered)}</p>
      {choosing && (
        <ul className="consent-list">
          {view.offered.map((c) => (
            <li key={c} className="consent-item">
              <div>
                <div className="consent-item-title" id={`consent-${c}`}>{CATEGORY_TEXT[c].title}</div>
                <p className="consent-text mt-0.5">{CATEGORY_TEXT[c].text}</p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={draft[c] === true}
                aria-labelledby={`consent-${c}`}
                className="switch shrink-0"
                onClick={() => setDraft((d) => ({ ...d, [c]: !d[c] }))}
              />
            </li>
          ))}
        </ul>
      )}
      <div className="consent-actions">
        <button type="button" className="btn-outline btn-sm" onClick={() => acceptAll()}>Accept all</button>
        <button type="button" className="btn-outline btn-sm" onClick={() => rejectAll()}>Reject all</button>
        {choosing
          ? <button type="button" className="btn-outline btn-sm" onClick={() => saveChoices(draft)}>Save choices</button>
          : <button type="button" className="btn-ghost btn-sm" onClick={() => setChoosing(true)}>Choose</button>}
        <Link to="/privacy" className="link text-xs">Privacy Policy</Link>
      </div>
    </section>
  );
}
