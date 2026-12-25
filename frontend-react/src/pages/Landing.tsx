import { useEffect } from 'react';
import { Link } from 'react-router';
import CtaBand from '../components/CtaBand';
import { DocBody, DocHead, Faq, Related, sectionId } from '../components/DocPage';
import Icon from '../components/Icon';
import LeadCapture from '../components/LeadCapture';
import LuaBlock from '../components/LuaBlock';
import { BUILD_CATALOG_V2 } from '../lib/buildCatalogV2';
import { landingCta } from '../lib/creditsV2';
import { type LandingPage } from '../lib/landingPages';
import { usePrices } from '../lib/prices';
import { PAGE_LINK_LABELS } from '../lib/pageLinks';

const FAQ_TITLE = 'Frequently asked questions';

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

  const index = [
    ...page.sections.map((s) => s.heading), example.heading, ...(table ? [table.caption] : []), FAQ_TITLE,
  ].map((label) => ({ id: sectionId(label), label }));

  return (
    <article>
      <DocHead title={page.h1} lead={page.lead}>
        <div className="mt-7 flex flex-col gap-3 sm:flex-row">
          <Link to={page.cta.to} className="btn-primary btn-lg">{page.cta.label} <Icon name="arrowRight" /></Link>
          <Link to="/pricing" className="btn-outline btn-lg">See pricing</Link>
        </div>
        {page.stackNote && <p className="mt-5 text-sm text-subtle">{page.stackNote}</p>}
      </DocHead>

      <DocBody index={index}>
        {page.sections.map((s) => (
          <section key={s.heading} aria-labelledby={sectionId(s.heading)}>
            <h2 id={sectionId(s.heading)} className="h-section">{s.heading}</h2>
            {s.paragraphs.map((p) => <p key={p} className="mt-4 text-lg text-muted">{p}</p>)}
            {s.bullets && (
              <ul className="ticks mt-5">
                {s.bullets.map((b) => <li key={b}><Icon name="check" /><span>{b}</span></li>)}
              </ul>
            )}
          </section>
        ))}

        <section aria-labelledby={sectionId(example.heading)}>
          <h2 id={sectionId(example.heading)} className="h-section">{example.heading}</h2>
          <p className="mt-4 text-lg text-muted">{example.intro}</p>
          <blockquote className="card-quiet mt-5 text-lg">“{example.prompt}”</blockquote>
          <p className="mb-3 mt-6 text-muted">{example.promptNote}</p>
          <figure>
            <LuaBlock file={example.file} code={example.code} />
            <figcaption className="mt-3 text-sm text-subtle">{example.caption}</figcaption>
          </figure>
          {example.after?.map((p) => <p key={p} className="mt-4 text-lg text-muted">{p}</p>)}
        </section>

        {table && (
          <section aria-labelledby={sectionId(table.caption)}>
            <h2 id={sectionId(table.caption)} className="h-section">{table.caption}</h2>
            <table className="guide-table mt-5">
              <thead>
                <tr>{table.head.map((h) => <th key={h} scope="col">{h}</th>)}</tr>
              </thead>
              <tbody>
                {table.rows.map(([label, ...cells]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    {cells.map((c, i) => <td key={i} data-label={table.head[i + 1]} className="mono text-xs [overflow-wrap:anywhere]">{c}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        <section aria-labelledby={sectionId(FAQ_TITLE)}>
          <h2 id={sectionId(FAQ_TITLE)} className="h-section">{FAQ_TITLE}</h2>
          <Faq items={page.faq} />
        </section>

        <LeadCapture />
        <Related links={page.related.filter((p) => PAGE_LINK_LABELS[p]).map((p) => ({ to: p, label: PAGE_LINK_LABELS[p] }))} />
      </DocBody>

      <CtaBand title={page.cta.heading} body={signupCredits ? landingCta(page.cta.body, signupCredits) : page.cta.body}>
        <Link to={page.cta.to} className="btn-primary btn-lg">{page.cta.label} <Icon name="arrowRight" /></Link>
      </CtaBand>
    </article>
  );
}
