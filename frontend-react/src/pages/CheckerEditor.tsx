import { useEffect } from 'react';
import { Link } from 'react-router';
import CopyBox from '../components/CopyBox';
import Icon from '../components/Icon';
import {
  CLAUDE_CODE_COMMAND, CLAUDE_CODE_REQUEST, CURSOR_MCP_JSON, EDITOR_PAGE, LIMIT_LINE, MARKETPLACE_URL, NPM_URL,
  OPEN_VSX_URL, VSCODE_URI, cursorInstallLink,
} from '../lib/checkerEditor';
import { CHECKER_PATH } from '../lib/scriptChecker';

const external = { target: '_blank', rel: 'noopener noreferrer' } as const;

/** /fivem-script-checker-editor: the free Script Checker from VS Code, Cursor
 * and Claude Code. Every word, link and command is lib/checkerEditor.ts; this
 * file is the markup. Plain, no motion: the build prerenders it, and the raw
 * HTML must show everything. Title, description and canonical come from
 * RouteSeo (lib/seo.ts), the FAQ's JSON-LD from src/prerender.tsx. */
export default function CheckerEditor() {
  useEffect(() => { window.scrollTo(0, 0); }, []);
  const p = EDITOR_PAGE;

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
            <a href={MARKETPLACE_URL} className="btn-primary btn-lg" {...external}>
              <Icon name="download" /> {p.vscode.marketplaceLabel}
            </a>
            <Link to={CHECKER_PATH} className="btn-outline btn-lg">Check on the web instead</Link>
          </div>
        </div>
      </header>

      <div className="page-narrow section-tight flex flex-col gap-12">
        <section aria-labelledby="editor-vscode">
          <h2 id="editor-vscode" className="h-section">{p.vscode.heading}</h2>
          <p className="mt-4 text-muted leading-relaxed">{p.vscode.intro}</p>
          <div className="mt-5 flex flex-col gap-3 sm:flex-row">
            <a href={MARKETPLACE_URL} className="btn-outline" {...external}>
              <Icon name="download" /> {p.vscode.marketplaceLabel}
            </a>
            <a href={VSCODE_URI} className="btn-outline"><Icon name="code" /> {p.vscode.openLabel}</a>
          </div>
          <ol className="mt-6 flex flex-col gap-3">
            {p.vscode.steps.map((step, i) => (
              <li key={step} className="flex gap-3 text-muted leading-relaxed">
                <span className="chip shrink-0" aria-hidden="true">{i + 1}</span>
                <span>{step}</span>
              </li>
            ))}
          </ol>
          <p className="mt-6 text-muted leading-relaxed">{p.vscode.after}</p>
          {/* Placeholder until the extension is published: replace with a real
              capture of the Problems panel (an <img> with width and height). */}
          <figure className="mt-6">
            <div
              role="img"
              aria-label={p.vscode.screenshot}
              className="flex aspect-[16/7] items-center justify-center gap-2 rounded-2xl border border-dashed border-line-strong bg-surface px-4 text-center text-sm text-subtle"
            >
              <Icon name="image" /> {p.vscode.screenshot}
            </div>
          </figure>
        </section>

        <section aria-labelledby="editor-openvsx">
          <h2 id="editor-openvsx" className="h-section">{p.openVsx.heading}</h2>
          <p className="mt-4 text-muted leading-relaxed">{p.openVsx.text}</p>
          <div className="mt-5">
            <a href={OPEN_VSX_URL} className="btn-outline" {...external}><Icon name="download" /> {p.openVsx.label}</a>
          </div>
        </section>

        <section aria-labelledby="editor-claude-code">
          <h2 id="editor-claude-code" className="h-section">{p.claudeCode.heading}</h2>
          <p className="mt-4 text-muted leading-relaxed">{p.claudeCode.intro}</p>
          <div className="mt-4"><CopyBox label="Terminal" text={CLAUDE_CODE_COMMAND} /></div>
          <p className="mt-6 text-muted leading-relaxed">{p.claudeCode.ask}</p>
          <div className="mt-4"><CopyBox label="Example request" text={CLAUDE_CODE_REQUEST} /></div>
          <p className="mt-6 text-muted leading-relaxed">
            {p.claudeCode.after}{' '}
            <a href={NPM_URL} className="link" {...external}>{p.claudeCode.npmLabel}</a>
          </p>
        </section>

        <section aria-labelledby="editor-cursor-mcp">
          <h2 id="editor-cursor-mcp" className="h-section">{p.cursorMcp.heading}</h2>
          <p className="mt-4 text-muted leading-relaxed">{p.cursorMcp.intro}</p>
          <div className="mt-4"><CopyBox label="mcp.json" text={CURSOR_MCP_JSON} /></div>
          <p className="mt-6 text-muted leading-relaxed">{p.cursorMcp.installNote}</p>
          <div className="mt-4">
            <a href={cursorInstallLink()} className="btn-outline"><Icon name="plus" /> {p.cursorMcp.installLabel}</a>
          </div>
          <p className="mt-6 text-muted leading-relaxed">{p.cursorMcp.after}</p>
        </section>

        <section aria-labelledby="editor-sent">
          <h2 id="editor-sent" className="h-section">{p.sent.heading}</h2>
          <p className="mt-4 text-muted leading-relaxed">{p.sent.intro}</p>
          <ul className="mt-4 flex flex-col gap-2.5">
            {p.sent.never.map((t) => (
              <li key={t} className="flex gap-3 text-muted leading-relaxed">
                <span className="mt-1 shrink-0 text-subtle"><Icon name="ban" /></span>
                <span>{t}</span>
              </li>
            ))}
          </ul>
          {p.sent.after.map((t) => <p key={t} className="mt-4 text-muted leading-relaxed">{t}</p>)}
        </section>

        <section aria-labelledby="editor-limits">
          <h2 id="editor-limits" className="h-section">{p.limits.heading}</h2>
          <ul className="mt-4 flex flex-col gap-2.5">
            {p.limits.items.map((t) => (
              <li key={t} className="flex gap-3 text-muted leading-relaxed">
                <span className="mt-1 shrink-0 text-subtle"><Icon name="info" /></span>
                <span>{t}</span>
              </li>
            ))}
          </ul>
          <p className="notice notice-accent mt-6 text-sm"><Icon name="info" /> {LIMIT_LINE}</p>
        </section>

        <section aria-labelledby="editor-faq">
          <h2 id="editor-faq" className="h-section">Frequently asked questions</h2>
          <div className="mt-6 flex flex-col gap-3">
            {p.faq.map((f) => (
              <div key={f.q} className="card">
                <h3 className="h-card">{f.q}</h3>
                <p className="mt-2 text-muted leading-relaxed">{f.a}</p>
              </div>
            ))}
          </div>
        </section>

        <nav aria-label="Related pages">
          <div className="field-label mb-3">Related</div>
          <ul className="flex flex-wrap gap-x-6 gap-y-2">
            {p.related.map((r) => (
              <li key={r.to}><Link to={r.to} className="link">{r.label}</Link></li>
            ))}
          </ul>
        </nav>
      </div>
    </article>
  );
}
