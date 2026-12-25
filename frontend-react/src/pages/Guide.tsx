import { useEffect, type ReactNode } from 'react';
import { Link } from 'react-router';
import CtaBand from '../components/CtaBand';
import { DocBody, DocHead, Related, sectionId } from '../components/DocPage';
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
    ? <code key={i} className="mono rounded bg-surface-3 px-1 py-0.5 text-[0.86em] text-ink [overflow-wrap:anywhere]">{part.text}</code>
    : <span key={i}>{part.text}</span>));
}

function Block({ block }: { block: GuideBlock }) {
  switch (block.kind) {
    case 'p':
      return <p className="mt-4 text-lg text-muted"><Inline text={block.text} /></p>;
    case 'code':
      return <div className="mt-5"><LuaBlock file={block.label} code={block.code} /></div>;
    case 'list':
      return block.ordered ? (
        <ol className="ticks mt-5">
          {block.items.map((item, i) => (
            <li key={item}><span className="font-bold tabular-nums text-ink">{i + 1}</span><span><Inline text={item} /></span></li>
          ))}
        </ol>
      ) : (
        <ul className="ticks mt-5">
          {block.items.map((item) => (
            <li key={item}>
              {/* A dash, not a tick: half of these lists name what fails. */}
              <span className="text-subtle" aria-hidden="true">–</span>
              <span><Inline text={item} /></span>
            </li>
          ))}
        </ul>
      );
    case 'table':
      return (
        <div className="mt-5">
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

  const index = [...page.sections.map((s) => s.heading), 'Sources'].map((label) => ({ id: sectionId(label), label }));

  return (
    <article>
      <DocHead quiet title={page.h1} lead={page.lead}>
        <div className="mt-7">
          <Link to={cta.to} className={CTA_BUTTON}><Icon name="shield" /> {cta.label}</Link>
        </div>
      </DocHead>

      <DocBody index={index}>
        {page.sections.map((s) => (
          <section key={s.heading} aria-labelledby={sectionId(s.heading)}>
            <h2 id={sectionId(s.heading)} className="h-section">{s.heading}</h2>
            {s.blocks.map((block, i) => <Block key={i} block={block} />)}
          </section>
        ))}

        <section aria-labelledby="sources">
          <h2 id="sources" className="h-section">Sources</h2>
          <ul className="mt-4 flex flex-col gap-1.5">
            {page.sources.map((s) => (
              <li key={s.href}>
                <a href={s.href} target="_blank" rel="noopener noreferrer" className="link">{s.label}</a>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm text-subtle">{page.checked}</p>
        </section>

        <Related links={page.related.filter((p) => PAGE_LINK_LABELS[p]).map((p) => ({ to: p, label: PAGE_LINK_LABELS[p] }))} />
      </DocBody>

      <CtaBand title={cta.heading} body={<><Inline text={cta.body} /> <Link to={cta.secondary.to} className="link">{cta.secondary.label}</Link></>}>
        <Link to={cta.to} className={CTA_BUTTON}><Icon name="shield" /> {cta.label}</Link>
      </CtaBand>
    </article>
  );
}
