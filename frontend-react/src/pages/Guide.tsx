import { useEffect, type ReactNode } from 'react';
import { Link } from 'react-router';
import Icon from '../components/Icon';
import LuaBlock from '../components/LuaBlock';
import { inlineParts, type GuideBlock, type GuidePage } from '../lib/guidePages';
import { PAGE_LINK_LABELS } from '../lib/pageLinks';

/** The call to action names the whole offer, so its label may wrap on a phone
 * (a .btn never wraps on its own). */
const CTA_BUTTON = 'btn-primary btn-lg whitespace-normal py-3 text-center leading-snug';

/** A copy string with its `backtick` parts as inline code. */
function Inline({ text }: { text: string }): ReactNode {
  return inlineParts(text).map((part, i) => (part.code
    ? <code key={i} className="mono rounded bg-white/[0.06] px-1 py-0.5 text-[0.86em] text-ink [overflow-wrap:anywhere]">{part.text}</code>
    : <span key={i}>{part.text}</span>));
}

function Block({ block }: { block: GuideBlock }) {
  switch (block.kind) {
    case 'p':
      return <p className="mt-4 text-muted leading-relaxed"><Inline text={block.text} /></p>;
    case 'code':
      return <div className="mt-5"><LuaBlock file={block.label} code={block.code} /></div>;
    case 'list':
      return block.ordered ? (
        <ol className="mt-4 flex flex-col gap-3">
          {block.items.map((item, i) => (
            <li key={item} className="flex gap-3 text-muted leading-relaxed">
              <span className="mono mt-0.5 shrink-0 text-sm font-semibold text-accent tabular-nums">{i + 1}.</span>
              <span><Inline text={item} /></span>
            </li>
          ))}
        </ol>
      ) : (
        <ul className="mt-4 flex flex-col gap-2.5">
          {block.items.map((item) => (
            <li key={item} className="flex gap-3 text-muted leading-relaxed">
              {/* A dot, not a tick: half of these lists name what fails. */}
              <span className="mt-[0.7em] h-1.5 w-1.5 shrink-0 rounded-full bg-accent" aria-hidden="true" />
              <span><Inline text={item} /></span>
            </li>
          ))}
        </ul>
      );
    case 'table':
      return (
        <div className="card mt-5 overflow-hidden !p-0">
          <table className="guide-table">
            <thead>
              <tr>
                {block.head.map((h, i) => (
                  <th key={i} scope="col">{h || <span className="sr-only">Part</span>}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map(([first, ...cells]) => (
                <tr key={first}>
                  <th scope="row"><Inline text={first} /></th>
                  {/* data-label: the column's name above the cell on a phone (index.css .guide-table). */}
                  {cells.map((c, i) => <td key={i} data-label={block.head[i + 1]}><Inline text={c} /></td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
  }
}

/** A public guide page (lib/guidePages.ts). Plain markup, no motion: the
 * build prerenders it, and the raw HTML must show everything. Title,
 * description and canonical come from RouteSeo (lib/seo.ts). */
export default function Guide({ page }: { page: GuidePage }) {
  useEffect(() => { window.scrollTo(0, 0); }, [page.path]);
  const { cta } = page;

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
          <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
            <Link to={cta.to} className={CTA_BUTTON}><Icon name="shield" /> {cta.label}</Link>
          </div>
        </div>
      </header>

      <div className="page-narrow section-tight flex flex-col gap-12">
        {page.sections.map((s) => (
          <section key={s.heading}>
            <h2 className="h-section">{s.heading}</h2>
            {s.blocks.map((block, i) => <Block key={i} block={block} />)}
          </section>
        ))}

        <section className="card card-accent text-center">
          <h2 className="h-section">{cta.heading}</h2>
          <p className="lead mx-auto mt-3 max-w-xl"><Inline text={cta.body} /></p>
          <Link to={cta.to} className={`${CTA_BUTTON} mt-6`}><Icon name="shield" /> {cta.label}</Link>
          <p className="mt-4 text-sm">
            <Link to={cta.secondary.to} className="link">{cta.secondary.label}</Link>
          </p>
        </section>

        <section>
          <h2 className="h-card">Sources</h2>
          <ul className="mt-3 flex flex-col gap-1.5 text-sm">
            {page.sources.map((s) => (
              <li key={s.href}>
                <a href={s.href} target="_blank" rel="noopener noreferrer" className="link">{s.label}</a>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm text-subtle">{page.checked}</p>
        </section>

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
