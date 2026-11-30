import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import Icon from '../components/Icon';
import { ApiError } from '../lib/api';
import { checkFiles, checkZip, recordCta } from '../lib/checkerApi';
import { EDITOR_LINK_LABEL, EDITOR_PATH } from '../lib/checkerEditor';
import { CHECKER_RULES } from '../lib/checkerRules';
import { LANDING_LINK_LABELS, LANDING_PAGES } from '../lib/landingPages';
import {
  CHECKER_FAQ, CTA_LINKS, MAX_FILES, MAX_ZIP_BYTES, backdoorFindings, backdoorVerdict, checkErrorMessage,
  groupFindings, noteFindings, pasteProblem,
  pastedFiles, sizeText, summaryText, zipProblem, type CheckFinding, type CheckResult, type PastedFile,
} from '../lib/scriptChecker';

const pillClass = (severity: CheckFinding['severity']) =>
  severity === 'error' ? 'status-pill is-bad' : severity === 'warning' ? 'status-pill is-warn' : 'status-pill';

function FindingRow({ f }: { f: CheckFinding }) {
  return (
    <li className="flex flex-col gap-1 px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className={pillClass(f.severity)}>{f.severity}</span>
        <span className="mono text-xs text-subtle">{f.file ?? 'resource'}{f.line ? `:${f.line}` : ''}</span>
        <span className="mono text-xs text-faint">{f.rule}</span>
      </div>
      <p className="text-muted">{f.message}</p>
      <p className="text-subtle"><span className="font-medium text-text">Fix:</span> {f.fix}</p>
    </li>
  );
}

/** The result's Backdoor check: on every result, so a clean one says what was
 * scanned for instead of saying nothing (lib/scriptChecker.ts backdoorVerdict). */
function BackdoorCheck({ result }: { result: CheckResult }) {
  const verdict = backdoorVerdict(result);
  const found = backdoorFindings(result);
  const tone = verdict.found ? 'is-bad' : verdict.scanned ? 'is-ok' : '';
  return (
    <div className="result" role="group" aria-labelledby="checker-backdoor">
      <div className="flex flex-col gap-1.5 px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 id="checker-backdoor" className="flex items-center gap-2 text-sm font-medium">
            <Icon name="shield" /> Backdoor check
          </h3>
          <span className={`status-pill ${tone}`}>
            <Icon name={verdict.found ? 'warning' : verdict.scanned ? 'check' : 'info'} /> {verdict.title}
          </span>
        </div>
        <p className="text-xs text-subtle leading-relaxed">{verdict.text}</p>
      </div>
      {found.length > 0 && (
        <ul className="divide-y divide-line border-t border-line">
          {found.map((f, i) => <FindingRow key={`${f.rule}-${f.file}-${f.line}-${i}`} f={f} />)}
        </ul>
      )}
    </div>
  );
}

/** "Run this check from your editor →": under the intro and under every
 * result. A click is counted like the tools' links (target "editor"). */
function EditorLink({ className }: { className: string }) {
  return (
    <p className={className}>
      <Link to={EDITOR_PATH} className="link" onClick={() => recordCta('editor')}>{EDITOR_LINK_LABEL} →</Link>
    </p>
  );
}

type Mode = 'paste' | 'zip';
interface Row extends PastedFile { id: number }

const row = (id: number, name = ''): Row => ({ id, name, content: '' });

/** The free FiveM Script Checker (backend script_checker.py): paste files or
 * upload a zip, get the deterministic checks' findings by file and line. No
 * account, no credits, no model call, nothing stored. Prerendered at build
 * time like the landing pages, so the rule list below the tool is the page a
 * crawler reads; title and description come from ROUTE_SEO (lib/seo.ts). */
export default function ScriptChecker() {
  const [mode, setMode] = useState<Mode>('paste');
  // Ids from a ref, not a module counter: StrictMode runs the initializer twice.
  const [rows, setRows] = useState<Row[]>(() => [row(1, 'fxmanifest.lua'), row(2, 'client.lua')]);
  const nextRowId = useRef(3);
  const [zip, setZip] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CheckResult | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  // A link to a section (#checker-rules, from the editor page and the
  // extension's README) lands on it; any other arrival starts at the top.
  useEffect(() => {
    const target = window.location.hash ? document.getElementById(window.location.hash.slice(1)) : null;
    if (target) target.scrollIntoView();
    else window.scrollTo(0, 0);
  }, []);
  useEffect(() => {
    if (result) resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [result]);

  function update(id: number, patch: Partial<PastedFile>) {
    setRows((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setError(null);
    let problem: string | null;
    if (mode === 'paste') problem = pasteProblem(pastedFiles(rows));
    else problem = zip ? zipProblem(zip.name, zip.size) : 'Choose a .zip of the resource folder first.';
    if (problem) { setError(problem); return; }
    setBusy(true);
    try {
      const r = mode === 'paste' ? await checkFiles(pastedFiles(rows)) : await checkZip(zip!);
      setResult(r);
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiError ? checkErrorMessage(err.status, err.body) : checkErrorMessage(null, null));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article>
      <header className="relative overflow-hidden border-b border-line">
        <div
          className="pointer-events-none absolute inset-0"
          aria-hidden="true"
          style={{ background: 'radial-gradient(ellipse 70% 60% at 85% 0%, rgba(249,115,22,0.10), transparent 60%)' }}
        />
        <div className="page-narrow section-tight relative">
          <div className="eyebrow mb-4">Free tool</div>
          <h1 className="h-page">Free FiveM Script Checker</h1>
          <p className="lead mt-5">
            Paste a resource's fxmanifest.lua and scripts, or upload its zip, and get the problems these checks can
            find listed by file and line: manifest mistakes like game 'gtav', Lua that does not compile, io and
            package use, NUI text fields without focus, and ESX, QBCore or Qbox mix-ups. No account, no AI, and your
            code is checked in memory and not kept.
          </p>
          <EditorLink className="mt-4 text-sm" />
        </div>
      </header>

      <div className="page-narrow section-tight flex flex-col gap-12">
        <section aria-labelledby="checker-tool">
          <h2 id="checker-tool" className="h-section">Check a resource</h2>
          <form className="card mt-4 flex flex-col gap-4" onSubmit={submit} noValidate>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="mini-seg" role="group" aria-label="Input">
                <button type="button" aria-pressed={mode === 'paste'} onClick={() => setMode('paste')}>
                  <Icon name="files" /> Paste files
                </button>
                <button type="button" aria-pressed={mode === 'zip'} onClick={() => setMode('zip')}>
                  <Icon name="upload" /> Upload a zip
                </button>
              </div>
              <span className="text-xs text-subtle">
                {mode === 'paste' ? `Up to ${MAX_FILES} files.` : `One .zip up to ${sizeText(MAX_ZIP_BYTES)}, ${MAX_FILES} files.`}
              </span>
            </div>

            {mode === 'paste' ? (
              <div className="flex flex-col gap-3">
                {rows.map((row, i) => (
                  <div key={row.id} className="card-quiet !p-3 flex flex-col gap-2">
                    <div className="flex items-center gap-2">
                      <label htmlFor={`file-name-${row.id}`} className="sr-only">File {i + 1} path</label>
                      <input
                        id={`file-name-${row.id}`}
                        className="input-dark mono !py-2 text-xs"
                        placeholder="client/main.lua"
                        value={row.name}
                        onChange={(e) => update(row.id, { name: e.target.value })}
                        spellCheck={false}
                        autoComplete="off"
                      />
                      {rows.length > 1 && (
                        <button type="button" className="icon-btn shrink-0" aria-label={`Remove file ${i + 1}`}
                                onClick={() => setRows((rs) => rs.filter((r) => r.id !== row.id))}>
                          <Icon name="trash" />
                        </button>
                      )}
                    </div>
                    <label htmlFor={`file-content-${row.id}`} className="sr-only">File {i + 1} contents</label>
                    <textarea
                      id={`file-content-${row.id}`}
                      className="input-dark mono text-xs"
                      rows={row.content ? 10 : 4}
                      placeholder={row.name.toLowerCase().endsWith('fxmanifest.lua') ? "fx_version 'cerulean'\ngame 'gta5'\n…" : 'Paste the file here'}
                      value={row.content}
                      onChange={(e) => update(row.id, { content: e.target.value })}
                      spellCheck={false}
                    />
                  </div>
                ))}
                {rows.length < MAX_FILES && (
                  <div>
                    <button type="button" className="btn-ghost btn-sm" onClick={() => setRows((rs) => [...rs, row(nextRowId.current++)])}>
                      <Icon name="plus" /> Add a file
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <div className="card-quiet !p-4 flex flex-col gap-3">
                <label htmlFor="checker-zip" className="text-sm text-muted">
                  Zip the resource folder (the one with fxmanifest.lua in it). Images and sounds count toward the file
                  limit but are not read, so a zip of just the code folders is best.
                </label>
                <input
                  id="checker-zip"
                  type="file"
                  accept=".zip,application/zip"
                  className="block text-sm text-muted file:mr-3 file:rounded-md file:border-0 file:bg-surface-3 file:px-3 file:py-1.5 file:text-sm file:text-text"
                  onChange={(e) => { setZip(e.target.files?.[0] ?? null); setError(null); }}
                />
                {zip && <p className="text-xs text-subtle mono">{zip.name} · {sizeText(zip.size)}</p>}
              </div>
            )}

            {error && <p role="alert" className="notice notice-error"><Icon name="warning" /> {error}</p>}

            <div className="flex flex-wrap items-center gap-4">
              <button type="submit" className="btn-primary" disabled={busy}>
                <Icon name="check" /> {busy ? 'Checking…' : 'Check it'}
              </button>
              <span className="text-xs text-subtle">Nothing you paste or upload is stored.</span>
            </div>
          </form>
        </section>

        {result && (
          <section ref={resultRef} aria-labelledby="checker-result" className="scroll-mt-24">
            <h2 id="checker-result" className="h-section">Result</h2>
            <div className="card mt-4 flex flex-col gap-4">
              <div className="flex flex-wrap items-center gap-3">
                <span className="chip">Framework: {result.framework}</span>
                <span className={`status-pill ${result.errors ? 'is-bad' : result.warnings ? 'is-warn' : 'is-ok'}`}>
                  <Icon name={result.errors ? 'warning' : 'check'} /> {summaryText(result)}
                </span>
              </div>
              <p className="text-xs text-subtle">{result.framework_reason}. {result.checked.length} file{result.checked.length === 1 ? '' : 's'} checked.</p>
              {result.notes.map((n) => <p key={n} className="notice notice-accent text-sm"><Icon name="info" /> {n}</p>)}

              <BackdoorCheck result={result} />

              {groupFindings(result, false).map((group) => (
                <div key={group.file} className="result">
                  <div className="flex items-center gap-2 border-b border-line px-4 py-3">
                    <Icon name="code" />
                    <span className="mono truncate text-xs text-subtle">{group.file}</span>
                  </div>
                  <ul className="divide-y divide-line">
                    {group.findings.map((f, i) => <FindingRow key={`${f.rule}-${f.line}-${i}`} f={f} />)}
                  </ul>
                </div>
              ))}

              {noteFindings(result).length > 0 && (
                <details className="result">
                  <summary className="cursor-pointer px-4 py-3 text-sm text-subtle">
                    Minor notes ({noteFindings(result).length}) — not counted above; official resources have these too
                  </summary>
                  <ul className="divide-y divide-line border-t border-line">
                    {noteFindings(result).map((f, i) => <FindingRow key={`${f.rule}-${f.file}-${f.line}-${i}`} f={f} />)}
                  </ul>
                </details>
              )}

              {result.errors === 0 && result.warnings === 0 && (
                <p className="text-sm text-muted">
                  None of the rules below matched. That is all it means: the checks do not judge logic, whether an
                  event can be abused, or anything they do not look for.
                </p>
              )}
            </div>

            <div className="card card-accent mt-6">
              <h3 className="h-card">Fix or convert it with RPForge</h3>
              <p className="mt-2 text-sm text-muted">
                Your files stay in this tab. Each link opens a tool where you upload what you want to send.
              </p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {CTA_LINKS.map((c) => (
                  <Link key={c.target} to={c.to} className="card-link !p-4" onClick={() => recordCta(c.target)}>
                    <div className="flex items-center gap-2 font-medium"><Icon name={c.target === 'fix' ? 'wrench' : 'convert'} /> {c.label}</div>
                    <p className="mt-1 text-xs text-subtle">{c.note}</p>
                  </Link>
                ))}
              </div>
            </div>
            <EditorLink className="mt-4 text-sm" />
          </section>
        )}

        <section aria-labelledby="checker-how">
          <h2 id="checker-how" className="h-section">How it works</h2>
          <p className="mt-4 text-muted leading-relaxed">
            The checker reads the manifest and the code the way FXServer would: the manifest's directives and file
            patterns, each Lua file through the real Lua 5.4 compiler with FiveM's CfxLua additions translated first,
            and the code as tokens, so a comment or a string that mentions io.open never counts as a call. The
            framework is read from the manifest first and from the code second. Every rule is a fixed fact about
            FiveM; none of them is a guess, and a rule that cannot be decided from the files you sent is skipped and
            says so.
          </p>
          <p className="mt-4 text-muted leading-relaxed">
            The manifest, compile and framework checks are the same deterministic ones that run on every script
            RPForge generates, before it is delivered. The paid pipeline adds more on top: security rules that trace
            what a client can send into money and item handlers, the NUI message and callback contract, and a
            headless FXServer boot.
          </p>
        </section>

        <section aria-labelledby="checker-rules">
          <h2 id="checker-rules" className="h-section scroll-mt-24">What it checks</h2>
          <p className="mt-4 text-muted">Every rule, with what it looks for. An error stops the resource or a part of it from working; a warning is something worth a look; a note is shown collapsed and not counted, because official resources have those too.</p>
          <dl className="mt-6 flex flex-col gap-4">
            {CHECKER_RULES.map((r) => (
              <div key={r.id} className="card !p-4">
                <dt className="rule-head flex flex-wrap items-center gap-2">
                  <span className={pillClass(r.severity)}>{r.severity}</span>
                  <span className="font-medium">{r.title}</span>
                  <span className="mono text-xs text-faint">{r.id}</span>
                </dt>
                <dd className="mt-2 text-sm text-muted leading-relaxed">{r.text}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section aria-labelledby="checker-not">
          <h2 id="checker-not" className="h-section">What it does not do</h2>
          <ul className="mt-4 flex flex-col gap-2.5">
            {[
              'It does not run your code, so it cannot find logic bugs, wrong event names between client and server, or a database query that fails at runtime.',
              'It does not judge how safe your events are. An event that pays money for a client-sent amount is a real problem this page does not look for; the backdoor rules look only for the three shapes listed above.',
              'It does not read images, sounds, fonts or anything but the code extensions listed above, and it does not open encrypted (Asset Escrow) resources.',
              'It does not keep anything. A result cannot be shared or reopened later.',
            ].map((t) => (
              <li key={t} className="flex gap-3 text-muted leading-relaxed">
                <span className="mt-1 shrink-0 text-subtle"><Icon name="ban" /></span>
                <span>{t}</span>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="checker-faq">
          <h2 id="checker-faq" className="h-section">Frequently asked questions</h2>
          <div className="mt-6 flex flex-col gap-3">
            {CHECKER_FAQ.map((f) => (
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
            {LANDING_PAGES.map((p) => (
              <li key={p.path}><Link to={p.path} className="link">{LANDING_LINK_LABELS[p.path]}</Link></li>
            ))}
            <li><Link to="/scriptforge" className="link">ScriptForge</Link></li>
          </ul>
        </nav>
      </div>
    </article>
  );
}
