import { Link } from 'react-router';
import { LANDING_LINK_LABELS, LANDING_PAGES } from '../lib/landingPages';

/** Any path no route claims. RouteSeo marks it noindex, and the build
 * prerenders it as dist/404.html, which Vercel serves with a 404 status — an
 * unknown URL used to get the homepage with a 200 and the homepage's canonical. */
export default function NotFound() {
  return (
    <section className="band-hot"><div className="page section">
      <h1 className="h-display">Page not found</h1>
      <p className="lead mt-6 max-w-2xl">There is nothing at this address. It may have moved, or the link has a typo.</p>
      <div className="mt-8 flex flex-col gap-3 sm:flex-row">
        <Link to="/" className="btn-primary btn-lg">Go to the homepage</Link>
        <Link to="/scriptforge" className="btn-outline btn-lg">Open ScriptForge</Link>
      </div>
      <nav aria-label="Generators" className="mt-12 flex flex-wrap gap-x-6 gap-y-2">
        {LANDING_PAGES.map((p) => <Link key={p.path} to={p.path} className="link">{LANDING_LINK_LABELS[p.path]}</Link>)}
        <Link to="/pricing" className="link">Pricing</Link>
      </nav>
    </div></section>
  );
}
