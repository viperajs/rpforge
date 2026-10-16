import { Link } from 'react-router-dom';
import Icon from '../components/Icon';
import { LANDING_LINK_LABELS, LANDING_PAGES } from '../lib/landingPages';

/** Any path no route claims. RouteSeo marks it noindex, and the build
 * prerenders it as dist/404.html, which Vercel serves with a 404 status — an
 * unknown URL used to get the homepage with a 200 and the homepage's canonical. */
export default function NotFound() {
  return (
    <section className="page-narrow section text-center">
      <div className="eyebrow mb-4">404</div>
      <h1 className="h-page">Page not found</h1>
      <p className="lead mx-auto mt-4 max-w-xl">There is nothing at this address. It may have moved, or the link has a typo.</p>
      <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
        <Link to="/" className="btn-primary btn-lg">Go to the homepage</Link>
        <Link to="/scriptforge" className="btn-outline btn-lg"><Icon name="sparkles" /> Open ScriptForge</Link>
      </div>
      <nav aria-label="Generators" className="mt-10 flex flex-wrap justify-center gap-x-6 gap-y-2 text-sm">
        {LANDING_PAGES.map((p) => <Link key={p.path} to={p.path} className="link">{LANDING_LINK_LABELS[p.path]}</Link>)}
        <Link to="/pricing" className="link">Pricing</Link>
      </nav>
    </section>
  );
}
