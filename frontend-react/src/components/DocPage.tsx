import { useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router';

/** The reading pages' shared layout (Landing, Guide, Legal, the Script Checker,
 * its editor page and the Handling Tuner): a title band, then the text in one
 * column with its own index beside it on a wide screen. Plain markup, no
 * motion: the build prerenders it, and the raw HTML shows everything. */

/** A heading's id, for the index and for links to it. */
export const sectionId = (heading: string): string =>
  heading.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60);

export interface IndexEntry { id: string; label: string }

/** The title, on orange; on light grey for a page that is only read. `side` sits beside it from lg up: a tool, or nothing. */
export function DocHead({ title, lead, children, side, quiet = false }: {
  title: string; lead?: ReactNode; children?: ReactNode; side?: ReactNode; quiet?: boolean;
}) {
  return (
    <header className={`doc-head ${quiet ? 'band-quiet' : 'band-hot'}`}>
      <div className={`doc-head-in ${side ? 'has-side' : ''}`}>
        <div>
          <h1 className="h-page">{title}</h1>
          {lead && <p className="lead mt-5 max-w-3xl">{lead}</p>}
          {children}
        </div>
        {side && <div className="sheet">{side}</div>}
      </div>
    </header>
  );
}

/** The page's own contents. The entry of the section being read is marked once
 * the page runs in a browser. */
function DocIndex({ entries }: { entries: IndexEntry[] }) {
  const [current, setCurrent] = useState<string | null>(null);
  const key = entries.map((e) => e.id).join(' ');
  useEffect(() => {
    const els = key.split(' ').map((id) => document.getElementById(id)).filter((el): el is HTMLElement => !!el);
    // The section being read: the last heading above the top third of the window.
    const mark = () => {
      const line = window.innerHeight * 0.35;
      setCurrent(els.filter((el) => el.getBoundingClientRect().top <= line).at(-1)?.id ?? null);
    };
    mark();
    window.addEventListener('scroll', mark, { passive: true });
    window.addEventListener('resize', mark);
    return () => { window.removeEventListener('scroll', mark); window.removeEventListener('resize', mark); };
  }, [key]);
  return (
    <nav className="doc-index" aria-label="On this page">
      <ul>
        {entries.map((e) => (
          <li key={e.id}><a href={`#${e.id}`} aria-current={current === e.id ? 'true' : undefined}>{e.label}</a></li>
        ))}
      </ul>
    </nav>
  );
}

export function DocBody({ index, children }: { index: IndexEntry[]; children: ReactNode }) {
  return (
    <div className="doc">
      <DocIndex entries={index} />
      <div className="doc-body">{children}</div>
    </div>
  );
}

export function Faq({ items }: { items: readonly { q: string; a: string }[] }) {
  return (
    <div className="faq mt-6">
      {items.map((f) => (
        <details key={f.q}>
          <summary>{f.q}</summary>
          <p>{f.a}</p>
        </details>
      ))}
    </div>
  );
}

export function Related({ links }: { links: { to: string; label: string }[] }) {
  return (
    <nav aria-label="Related pages">
      <h2 className="mb-3 font-bold">Related</h2>
      <ul className="flex flex-wrap gap-x-6 gap-y-2">
        {links.map((l) => <li key={l.to}><Link to={l.to} className="link">{l.label}</Link></li>)}
      </ul>
    </nav>
  );
}
