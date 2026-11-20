import { useEffect } from 'react';
import { Link } from 'react-router';
import Icon, { type IconName } from '../components/Icon';
import { LIMIT_LINE, SELLERS_PAGE, reportExample } from '../lib/sellersPage';

const GROUP_ICONS: Record<string, IconName> = { backdoors: 'shield', framework: 'code', start: 'server' };

/** /for-script-sellers: "Check your resource before you list it" — sends
 * people who sell FiveM resources to the free Script Checker. Copy and rule
 * groups are lib/sellersPage.ts (tested there); plain markup, no motion, so
 * the prerendered HTML carries everything. Title, description and canonical
 * come from RouteSeo (lib/seo.ts). */
export default function ForScriptSellers() {
  useEffect(() => { window.scrollTo(0, 0); }, []);
  const p = SELLERS_PAGE;

  return (
    <article>
      <header className="relative overflow-hidden border-b border-line">
        <div
          className="pointer-events-none absolute inset-0"
          aria-hidden="true"
          style={{ background: 'radial-gradient(ellipse 70% 60% at 85% 0%, rgba(249,115,22,0.10), transparent 60%)' }}
        />
        <div className="page-narrow section-tight relative">
          <div className="eyebrow mb-4">{p.eyebrow}</div>
          <h1 className="h-page">{p.h1}</h1>
          <p className="lead mt-5">{p.lead}</p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Link to={p.cta.to} className="btn-primary btn-lg"><Icon name="shield" /> {p.cta.label}</Link>
            <a href="#what-it-checks" className="btn-outline btn-lg">{p.checks.heading}</a>
          </div>
        </div>
      </header>

      <div className="page-narrow section-tight flex flex-col gap-12">
        <section aria-labelledby="sellers-why">
          <h2 id="sellers-why" className="h-section">{p.problem.heading}</h2>
          {p.problem.paragraphs.map((t) => <p key={t} className="mt-4 text-muted leading-relaxed">{t}</p>)}
        </section>

        <section id="what-it-checks" aria-labelledby="sellers-checks" className="scroll-mt-24">
          <h2 id="sellers-checks" className="h-section">{p.checks.heading}</h2>
          <p className="mt-4 text-muted leading-relaxed">{p.checks.intro}</p>
          <div className="mt-6 flex flex-col gap-4">
            {p.checks.groups.map((g) => (
              <div key={g.id} className="card">
                <h3 className="h-card flex items-center gap-2.5">
                  <span className="text-accent"><Icon name={GROUP_ICONS[g.id] ?? 'check'} /></span> {g.title}
                </h3>
                <p className="mt-1 text-sm text-subtle">{g.question}</p>
                <ul className="mt-4 flex flex-col gap-3">
                  {g.items.map((item) => (
                    <li key={item.text} className="flex gap-3 leading-relaxed">
                      <span className="mt-1 shrink-0 text-accent"><Icon name="check" /></span>
                      <span className="min-w-0">
                        <span className="text-muted">{item.text}</span>
                        <span className="mono mt-0.5 block text-[0.7rem] text-faint [overflow-wrap:anywhere]">{item.rules.join(' · ')}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>

        <section aria-labelledby="sellers-not">
          <h2 id="sellers-not" className="h-section">{p.notChecked.heading}</h2>
          {p.notChecked.paragraphs.map((t) => <p key={t} className="mt-4 text-muted leading-relaxed">{t}</p>)}
          <p className="notice notice-accent mt-5 text-sm"><Icon name="info" /> {LIMIT_LINE}</p>
        </section>

        <section aria-labelledby="sellers-steps">
          <h2 id="sellers-steps" className="h-section">{p.steps.heading}</h2>
          <ol className="mt-6 flex flex-col gap-3">
            {p.steps.items.map((s, i) => (
              <li key={s.title} className="card flex gap-4">
                <span className="step-num" aria-hidden="true">{i + 1}</span>
                <div className="min-w-0">
                  <h3 className="h-card">{s.title}</h3>
                  <p className="mt-1.5 text-muted leading-relaxed">{s.text}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="sellers-report">
          <h2 id="sellers-report" className="h-section">{p.report.heading}</h2>
          {p.report.paragraphs.map((t) => <p key={t} className="mt-4 text-muted leading-relaxed">{t}</p>)}
          <figure className="mt-5">
            <div className="result">
              <div className="flex items-center gap-2 border-b border-line px-4 py-3">
                <Icon name="clipboard" />
                <span className="text-xs text-subtle">{p.report.caption}</span>
              </div>
              <pre className="mono m-0 overflow-x-auto whitespace-pre-wrap px-4 py-4 text-xs leading-relaxed text-muted [overflow-wrap:anywhere]" style={{ background: 'var(--code-bg)' }}>
                {reportExample().join('\n')}
              </pre>
            </div>
          </figure>
        </section>

        <section className="card card-accent text-center" aria-labelledby="sellers-cta">
          <h2 id="sellers-cta" className="h-section">{p.cta.heading}</h2>
          <p className="lead mx-auto mt-3 max-w-xl">{p.cta.body}</p>
          <Link to={p.cta.to} className="btn-primary btn-lg mt-6"><Icon name="shield" /> {p.cta.label}</Link>
          <div className="mx-auto mt-8 max-w-xl border-t border-line pt-6">
            <p className="text-sm text-muted leading-relaxed">{p.generator.text}</p>
            <Link to={p.generator.to} className="btn-outline mt-4"><Icon name="sparkles" /> {p.generator.label}</Link>
          </div>
        </section>
      </div>
    </article>
  );
}
