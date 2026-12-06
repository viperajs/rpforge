import { useEffect } from 'react';
import { Link } from 'react-router';
import Icon from '../components/Icon';
import LeadCapture from '../components/LeadCapture';
import LuaBlock from '../components/LuaBlock';
import { BUILD_CATALOG_V2 } from '../lib/buildCatalogV2';
import { landingCta } from '../lib/creditsV2';
import { type LandingPage } from '../lib/landingPages';
import { usePrices } from '../lib/prices';
import { PAGE_LINK_LABELS } from '../lib/pageLinks';

/** A public SEO landing page (lib/landingPages.ts). Plain markup, no motion:
 * the build prerenders it, and the raw HTML must show everything. Title,
 * description and canonical come from RouteSeo (lib/seo.ts). */
export default function Landing({ page }: { page: LandingPage }) {
  useEffect(() => { window.scrollTo(0, 0); }, [page.path]);
  const { example, table } = page;
  // Credits v2: what a verified account starts with, from the server (or the
  // catalog the build read from it) — only once it is live.
  const { prices } = usePrices();
  const signupCredits = prices ? (prices.credits_v2 ? prices.signup_credits : undefined) : BUILD_CATALOG_V2?.signup_credits;

  return (
    <article>
      <header className="relative overflow-hidden border-b border-line">
        <div
          className="pointer-events-none absolute inset-0"
          aria-hidden="true"
          style={{ background: 'radial-gradient(ellipse 70% 60% at 85% 0%, rgba(249,115,22,0.10), transparent 60%)' }}
        />
        <div className="page-narrow section-tight relative">
          <div className="eyebrow mb-4">{page.eyebrow}</div>
          <h1 className="h-page">{page.h1}</h1>
          <p className="lead mt-5">{page.lead}</p>
          {page.stackNote && <p className="mt-4 text-sm text-subtle">{page.stackNote}</p>}
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Link to={page.cta.to} className="btn-primary btn-lg"><Icon name="sparkles" /> {page.cta.label}</Link>
            <Link to="/pricing" className="btn-outline btn-lg">See pricing</Link>
          </div>
        </div>
      </header>

      <div className="page-narrow section-tight flex flex-col gap-12">
        {page.sections.map((s) => (
          <section key={s.heading}>
            <h2 className="h-section">{s.heading}</h2>
            {s.paragraphs.map((p) => <p key={p} className="mt-4 text-muted leading-relaxed">{p}</p>)}
            {s.bullets && (
              <ul className="mt-4 flex flex-col gap-2.5">
                {s.bullets.map((b) => (
                  <li key={b} className="flex gap-3 text-muted leading-relaxed">
                    <span className="mt-1 shrink-0 text-accent"><Icon name="check" /></span>
                    <span>{b}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        ))}

        <section>
          <h2 className="h-section">{example.heading}</h2>
          <p className="mt-4 text-muted">{example.intro}</p>
          <blockquote className="card-quiet mt-3 !p-4 text-[0.95rem] leading-relaxed">“{example.prompt}”</blockquote>
          <p className="mt-6 mb-3 text-muted">{example.promptNote}</p>
          <figure>
            <LuaBlock file={example.file} code={example.code} />
            <figcaption className="mt-3 text-sm text-subtle leading-relaxed">{example.caption}</figcaption>
          </figure>
          {example.after?.map((p) => <p key={p} className="mt-4 text-muted leading-relaxed">{p}</p>)}
        </section>

        {table && (
          <section>
            <h2 className="h-section">{table.caption}</h2>
            <div className="table-scroll mt-4 card !p-0">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-line">
                    {table.head.map((h) => <th key={h} scope="col" className="px-4 py-3 font-semibold">{h}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {table.rows.map(([label, ...cells]) => (
                    <tr key={label} className="border-b border-line last:border-0 align-top">
                      <th scope="row" className="px-4 py-3 font-medium text-muted">{label}</th>
                      {cells.map((c, i) => <td key={i} className="mono px-4 py-3 text-xs [overflow-wrap:anywhere]">{c}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        <section>
          <h2 className="h-section">Frequently asked questions</h2>
          <div className="mt-6 flex flex-col gap-3">
            {page.faq.map((f) => (
              <div key={f.q} className="card">
                <h3 className="h-card">{f.q}</h3>
                <p className="mt-2 text-muted leading-relaxed">{f.a}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="card card-accent text-center">
          <h2 className="h-section">{page.cta.heading}</h2>
          <p className="lead mx-auto mt-3 max-w-xl">{signupCredits ? landingCta(page.cta.body, signupCredits) : page.cta.body}</p>
          <Link to={page.cta.to} className="btn-primary btn-lg mt-6"><Icon name="sparkles" /> {page.cta.label}</Link>
        </section>

        <LeadCapture />

        <nav aria-label="Related pages">
          <div className="field-label mb-3">Related</div>
          <ul className="flex flex-wrap gap-x-6 gap-y-2">
            {page.related.filter((p) => PAGE_LINK_LABELS[p]).map((p) => (
              <li key={p}><Link to={p} className="link">{PAGE_LINK_LABELS[p]}</Link></li>
            ))}
          </ul>
        </nav>
      </div>
    </article>
  );
}
