import { useEffect } from 'react';
import { Link } from 'react-router';
import CopyBox from '../components/CopyBox';
import { DocBody, DocHead, Faq, Related } from '../components/DocPage';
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
      <DocHead title={p.h1} lead={p.lead}>
        <div className="mt-7 flex flex-col gap-3 sm:flex-row">
          <a href={MARKETPLACE_URL} className="btn-primary btn-lg" {...external}>
            <Icon name="download" /> {p.vscode.marketplaceLabel}
          </a>
          <Link to={CHECKER_PATH} className="btn-outline btn-lg">Check on the web instead</Link>
        </div>
      </DocHead>

      <DocBody index={[
        { id: 'editor-vscode', label: p.vscode.heading }, { id: 'editor-openvsx', label: p.openVsx.heading },
        { id: 'editor-claude-code', label: p.claudeCode.heading }, { id: 'editor-cursor-mcp', label: p.cursorMcp.heading },
        { id: 'editor-sent', label: p.sent.heading }, { id: 'editor-limits', label: p.limits.heading },
        { id: 'editor-faq', label: 'Frequently asked questions' },
      ]}>
        <section aria-labelledby="editor-vscode">
          <h2 id="editor-vscode" className="h-section">{p.vscode.heading}</h2>
          <p className="mt-4 text-lg text-muted">{p.vscode.intro}</p>
          <div className="mt-5 flex flex-col gap-3 sm:flex-row">
            <a href={MARKETPLACE_URL} className="btn-outline" {...external}>
              <Icon name="download" /> {p.vscode.marketplaceLabel}
            </a>
            <a href={VSCODE_URI} className="btn-outline"><Icon name="code" /> {p.vscode.openLabel}</a>
          </div>
          <ol className="ticks mt-6">
            {p.vscode.steps.map((step, i) => (
              <li key={step}>
                <span className="font-bold tabular-nums text-ink" aria-hidden="true">{i + 1}</span>
                <span>{step}</span>
              </li>
            ))}
          </ol>
          <p className="mt-6 text-lg text-muted">{p.vscode.after}</p>
        </section>

        <section aria-labelledby="editor-openvsx">
          <h2 id="editor-openvsx" className="h-section">{p.openVsx.heading}</h2>
          <p className="mt-4 text-lg text-muted">{p.openVsx.text}</p>
          <div className="mt-5">
            <a href={OPEN_VSX_URL} className="btn-outline" {...external}><Icon name="download" /> {p.openVsx.label}</a>
          </div>
        </section>

        <section aria-labelledby="editor-claude-code">
          <h2 id="editor-claude-code" className="h-section">{p.claudeCode.heading}</h2>
          <p className="mt-4 text-lg text-muted">{p.claudeCode.intro}</p>
          <div className="mt-4"><CopyBox label="Terminal" text={CLAUDE_CODE_COMMAND} /></div>
          <p className="mt-6 text-lg text-muted">{p.claudeCode.ask}</p>
          <div className="mt-4"><CopyBox label="Example request" text={CLAUDE_CODE_REQUEST} /></div>
          <p className="mt-6 text-lg text-muted">
            {p.claudeCode.after}{' '}
            <a href={NPM_URL} className="link" {...external}>{p.claudeCode.npmLabel}</a>
          </p>
        </section>

        <section aria-labelledby="editor-cursor-mcp">
          <h2 id="editor-cursor-mcp" className="h-section">{p.cursorMcp.heading}</h2>
          <p className="mt-4 text-lg text-muted">{p.cursorMcp.intro}</p>
          <div className="mt-4"><CopyBox label="mcp.json" text={CURSOR_MCP_JSON} /></div>
          <p className="mt-6 text-lg text-muted">{p.cursorMcp.installNote}</p>
          <div className="mt-4">
            <a href={cursorInstallLink()} className="btn-outline"><Icon name="plus" /> {p.cursorMcp.installLabel}</a>
          </div>
          <p className="mt-6 text-lg text-muted">{p.cursorMcp.after}</p>
        </section>

        <section aria-labelledby="editor-sent">
          <h2 id="editor-sent" className="h-section">{p.sent.heading}</h2>
          <p className="mt-4 text-lg text-muted">{p.sent.intro}</p>
          <ul className="ticks mt-5">
            {p.sent.never.map((t) => (
              <li key={t}>
                <Icon name="ban" className="is-off" />
                <span>{t}</span>
              </li>
            ))}
          </ul>
          {p.sent.after.map((t) => <p key={t} className="mt-4 text-lg text-muted">{t}</p>)}
        </section>

        <section aria-labelledby="editor-limits">
          <h2 id="editor-limits" className="h-section">{p.limits.heading}</h2>
          <ul className="ticks mt-5">
            {p.limits.items.map((t) => (
              <li key={t}>
                <Icon name="info" className="is-off" />
                <span>{t}</span>
              </li>
            ))}
          </ul>
          <p className="notice notice-accent mt-6 text-sm"><Icon name="info" /> {LIMIT_LINE}</p>
        </section>

        <section aria-labelledby="editor-faq">
          <h2 id="editor-faq" className="h-section">Frequently asked questions</h2>
          <Faq items={p.faq} />
        </section>

        <Related links={p.related} />
      </DocBody>
    </article>
  );
}
