import { useEffect } from 'react';
import { Link, useLocation } from 'react-router';
import { acceptMarketing, metaTrack, rejectMarketing, startMetaTracking, useMetaGate } from '../lib/metaTracking';

/** The Meta Pixel's place in the app (lib/metaTracking.ts): asks the server
 * once whether tracking is on, sends a PageView on every route — held until
 * the visitor chooses, dropped if they refuse — and shows the cookie banner
 * while there is a choice to make. Renders nothing in the prerendered HTML
 * and nothing at all while tracking is off. Accept and Reject are the same
 * size and weight: refusing is as easy as accepting. */
export default function MetaPixel() {
  const { pathname } = useLocation();
  const { bannerOpen, consent } = useMetaGate();
  useEffect(() => { startMetaTracking(); }, []);
  useEffect(() => { metaTrack('PageView'); }, [pathname]);
  if (!bannerOpen) return null;
  return (
    <section className="consent-banner" aria-label="Cookie choice">
      <h2 className="consent-title">Cookies for our ads</h2>
      <p className="consent-text">
        With your OK we load Meta’s Pixel. It sets cookies and tells Meta which pages you open here and
        when you buy credits, so we can see which of our ads work. Your prompts and scripts are never sent.
        Without your OK nothing of Meta’s loads.
      </p>
      {consent && (
        <p className="consent-text mt-1">Your choice now: {consent === 'granted' ? 'accepted' : 'rejected'}.</p>
      )}
      <div className="consent-actions">
        <button type="button" className="btn-outline btn-sm" onClick={() => acceptMarketing()}>Accept</button>
        <button type="button" className="btn-outline btn-sm" onClick={() => rejectMarketing()}>Reject</button>
        <Link to="/privacy" className="link text-xs">Privacy Policy</Link>
      </div>
    </section>
  );
}
