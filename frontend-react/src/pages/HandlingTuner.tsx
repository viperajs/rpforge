import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router';
import AuthModal from '../components/AuthModal';
import Icon from '../components/Icon';
import UpgradeModal from '../components/UpgradeModal';
import { ApiError } from '../lib/api';
import { useAuth } from '../lib/auth';
import { covers, notifyCreditsChanged, useCredits } from '../lib/credits';
import { formatShortDate, saveBlob } from '../lib/format';
import {
  CHECKS, DRIVETRAINS, HANDLING_CREDITS, HONESTY, MAX_HANDLING_BYTES, MAX_VEHICLES_BYTES, NEVER_TUNED,
  PRESETS, SLIDERS, TUNED_GROUPS, adjustedText, handlingFaq, tunePrice, changesText, checkErrorMessage, countedFindings, defaultForm,
  defaultPick, fileProblem, formProblem, fromBase64, installNotes, itemLine, manifestLines, noteFindings, noteLength,
  sizeText, sliderWord, summaryText, textBytes, topSpeedHint, topSpeedLine, tuneBody, tuneErrorMessage, tuneResult,
  tuneStatus, toBase64,
  type CheckFinding, type CheckItem, type CheckResult, type Severity, type SliderKey, type SliderValue, type TuneForm,
  type TuneResult, type TuneRow,
} from '../lib/handling';
import { checkHandling, getTune, recentTunes, tuneHandling } from '../lib/handlingApi';
import { LANDING_LINK_LABELS, LANDING_PAGES } from '../lib/landingPages';
import { guardRefusal } from '../lib/limits';
import { trackEvent } from '../lib/presence';
import { CHECKER_PATH } from '../lib/scriptChecker';
import { shortfallFor, type Shortfall } from '../lib/shortfall';
import { buildActionCredits } from '../lib/buildCatalogV2';
import { usageLine } from '../lib/creditsV2';
import { usePrices, useV2 } from '../lib/prices';
import { useLimits } from '../lib/useLimits';

const pillClass = (severity: Severity) =>
  severity === 'error' ? 'status-pill is-bad' : severity === 'warning' ? 'status-pill is-warn' : 'status-pill';

interface Upload { name: string; bytes: Uint8Array }

function FindingRow({ f }: { f: CheckFinding }) {
  return (
    <li className="flex flex-col gap-1 px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className={pillClass(f.severity)}>{f.severity}</span>
        <span className="mono text-xs text-subtle">{f.file}{f.line ? `:${f.line}` : ''}</span>
        <span className="mono text-xs text-faint">{f.rule}</span>
      </div>
      <p className="text-muted">{f.message}</p>
      <p className="text-subtle"><span className="font-medium text-ink">Fix:</span> {f.fix}</p>
    </li>
  );
}

/** One of the form's less / same / more controls. */
function ThreeWay({ id, label, value, onChange }: {
  id: SliderKey; label: string; value: SliderValue; onChange: (v: SliderValue) => void;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
      <span id={`slider-${id}`} className="text-sm text-ink">{label}</span>
      <div className="mini-seg" role="group" aria-labelledby={`slider-${id}`}>
        {(['less', 'same', 'more'] as const).map((v) => (
          <button key={v} type="button" aria-pressed={value === v} onClick={() => onChange(v)}>
            {sliderWord(id, v)}
          </button>
        ))}
      </div>
    </div>
  );
}

/** A delivered tune: the download, every change with its reason, what was
 * held to its range or not used, and what to do with the file. */
function TuneResultCard({ result }: { result: TuneResult }) {
  const speed = topSpeedLine(result.top_speed);
  const [lineA, lineB] = manifestLines(result.file_name);
  return (
    <div className="flex flex-col gap-6">
      <div className="card flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <h3 className="h-card truncate">{result.title}</h3>
            <p className="mt-1 text-sm text-subtle">{changesText(result)} · {result.file_name} · {sizeText(result.bytes)}</p>
          </div>
          <button
            type="button"
            className="btn-primary"
            onClick={() => saveBlob(result.file_name, new Blob([fromBase64(result.file_b64)], { type: 'application/xml' }))}
          >
            <Icon name="download" /> Download {result.file_name}
          </button>
        </div>
        <p className="notice notice-accent text-sm"><Icon name="info" /> <span>{HONESTY[0]}</span></p>
      </div>

      <div className="card overflow-hidden !p-0">
        <table className="guide-table">
          <caption className="sr-only">What changed in {result.handling_name} and why</caption>
          <thead>
            <tr>
              <th scope="col">Value</th>
              <th scope="col">Before</th>
              <th scope="col">After</th>
              <th scope="col">Why</th>
            </tr>
          </thead>
          <tbody>
            {result.changes.map((c) => (
              <tr key={c.field}>
                <th scope="row">
                  <span className="block">{c.label}</span>
                  <span className="mono text-xs font-normal text-faint">{c.field}</span>
                </th>
                <td data-label="Before" className="mono whitespace-nowrap">{c.old}</td>
                <td data-label="After" className="mono whitespace-nowrap !text-ink">{c.new}</td>
                <td data-label="Why">{c.reason || 'Changed for the request.'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {speed && <p className="text-sm text-muted leading-relaxed">{speed}</p>}

      {result.adjusted.length > 0 && (
        <div className="result" role="group" aria-labelledby="tune-adjusted">
          <h4 id="tune-adjusted" className="flex items-center gap-2 border-b border-line px-4 py-3 text-sm font-medium">
            <Icon name="sliders" /> Held to the tuner's limits ({result.adjusted.length})
          </h4>
          <ul className="divide-y divide-line">
            {result.adjusted.map((a) => (
              <li key={`${a.field}-${a.applied}`} className="px-4 py-3 text-sm text-muted">{adjustedText(a)}</li>
            ))}
          </ul>
        </div>
      )}

      {result.dropped.length > 0 && (
        <div className="result" role="group" aria-labelledby="tune-dropped">
          <h4 id="tune-dropped" className="flex items-center gap-2 border-b border-line px-4 py-3 text-sm font-medium">
            <Icon name="ban" /> Proposed by the AI and not used ({result.dropped.length})
          </h4>
          <ul className="divide-y divide-line">
            {result.dropped.map((d, i) => (
              <li key={`${d.field}-${i}`} className="px-4 py-3 text-sm text-muted">
                <span className="mono text-xs text-subtle">{d.field}</span> — {d.why}
              </li>
            ))}
          </ul>
        </div>
      )}

      {result.notes.length > 0 && (
        <div>
          <div className="field-label mb-2">Notes from the tune</div>
          <ul className="flex flex-col gap-2">
            {result.notes.map((n) => <li key={n} className="text-sm text-muted leading-relaxed">{n}</li>)}
          </ul>
        </div>
      )}

      <div className="card card-quiet">
        <h3 className="h-card">Install it</h3>
        <ol className="mt-3 flex list-decimal flex-col gap-2.5 pl-5 text-sm text-muted leading-relaxed">
          {installNotes(result.handling_name, result.file_name).map((n) => <li key={n}>{n}</li>)}
        </ol>
        <pre className="mono mt-4 overflow-x-auto rounded-lg border border-line bg-[var(--code-bg)] p-3 text-xs text-muted">{`${lineA}\n${lineB}`}</pre>
        <p className="mt-3 text-xs text-subtle">{HONESTY[1]}</p>
      </div>
    </div>
  );
}

/** The Handling Tuner (backend handling_meta.py / handling_tune.py): upload a
 * handling.meta, get the free checks at once, pick a vehicle, say how it
 * should drive and get the file back with new values and a list of what
 * changed and why. Prerendered at build time like the Script Checker, so the
 * sections under the tool are the page a crawler reads; title and description
 * come from ROUTE_SEO (lib/seo.ts). */
export default function HandlingTuner() {
  const { token } = useAuth();
  const { credits, paid, trial } = useCredits();
  // What one tune costs: the server's price (GET /credits/prices), until it
  // answers the one the build read from it, else the old one (lib/handling.ts).
  const { prices, reload: reloadPrices } = usePrices();
  const v2 = useV2();
  const tuneCost = prices?.handling ?? buildActionCredits('handling') ?? HANDLING_CREDITS;
  const tunePriceText = tunePrice(tuneCost);
  const limits = useLimits();
  const [params] = useSearchParams();

  const [mode, setMode] = useState<'file' | 'paste'>('file');
  const [source, setSource] = useState<Upload | null>(null);
  const [pasted, setPasted] = useState('');
  const [vehicles, setVehicles] = useState<Upload | null>(null);
  const [checking, setChecking] = useState(false);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [check, setCheck] = useState<CheckResult | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [filter, setFilter] = useState('');
  const [form, setForm] = useState<TuneForm>(defaultForm);
  const [running, setRunning] = useState<{ written: boolean } | null>(null);
  const [tuneError, setTuneError] = useState<string | null>(null);
  const [result, setResult] = useState<TuneResult | null>(null);
  const [recent, setRecent] = useState<TuneRow[]>([]);
  const [authMode, setAuthMode] = useState<'login' | 'register' | null>(null);
  const [shortfall, setShortfall] = useState<Shortfall | null>(null);

  const checkSeq = useRef(0);
  const abort = useRef<AbortController | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);
  const checkRef = useRef<HTMLDivElement>(null);

  useEffect(() => { window.scrollTo(0, 0); }, []);
  // Leaving the page while the changes are being worked out cancels the tune
  // (uncharged), as the status line says.
  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => {
    if (result) resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [result]);

  const loadRecent = useCallback(() => {
    if (!token) { setRecent([]); return; }
    recentTunes().then(setRecent).catch(() => { /* the list is a convenience */ });
  }, [token]);
  useEffect(loadRecent, [loadRecent]);

  const openTune = useCallback((id: number) => {
    setTuneError(null);
    getTune(id)
      .then((row) => {
        const opened = tuneResult(row.result);
        if (opened) setResult(opened);
        else setTuneError('That tune could not be opened.');
      })
      .catch(() => setTuneError('That tune could not be opened. It may belong to another account.'));
  }, []);
  // /fivem-handling-tuner?tune=12: a tune opened from the Account history.
  const linked = params.get('tune');
  useEffect(() => {
    if (token && linked && /^\d{1,12}$/.test(linked)) openTune(Number(linked));
  }, [token, linked, openTune]);

  const runCheck = useCallback(async (handling: Upload, second: Upload | null) => {
    const seq = ++checkSeq.current;
    setChecking(true);
    setCheckError(null);
    setTuneError(null);
    setResult(null);
    try {
      const answer = await checkHandling(handling.bytes, second?.bytes);
      if (seq !== checkSeq.current) return;       // a newer file was picked meanwhile
      setCheck(answer);
      setPicked(defaultPick(answer.items));
      setFilter('');
      requestAnimationFrame(() => checkRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    } catch (err) {
      if (seq !== checkSeq.current) return;
      setCheck(null);
      setPicked(null);
      setCheckError(err instanceof ApiError ? checkErrorMessage(err.status, err.body) : checkErrorMessage(null, null));
    } finally {
      if (seq === checkSeq.current) setChecking(false);
    }
  }, []);

  async function pickHandling(file: File | undefined) {
    if (!file) return;
    const problem = fileProblem('handling.meta', file.name, file.size, limits.handling_meta_bytes || MAX_HANDLING_BYTES);
    if (problem) { setCheckError(problem); return; }
    const upload = { name: file.name, bytes: new Uint8Array(await file.arrayBuffer()) };
    setSource(upload);
    void runCheck(upload, vehicles);
  }

  async function pickVehicles(file: File | undefined) {
    if (!file) { setVehicles(null); if (source) void runCheck(source, null); return; }
    const problem = fileProblem('vehicles.meta', file.name, file.size, MAX_VEHICLES_BYTES);
    if (problem) { setCheckError(problem); return; }
    const upload = { name: file.name, bytes: new Uint8Array(await file.arrayBuffer()) };
    setVehicles(upload);
    if (source) void runCheck(source, upload);
  }

  function checkPasted(e: FormEvent) {
    e.preventDefault();
    const bytes = textBytes(pasted);
    const problem = pasted.trim() ? fileProblem('handling.meta', 'handling.meta', bytes.length, MAX_HANDLING_BYTES)
      : 'Paste the contents of the handling.meta first.';
    if (problem) { setCheckError(problem); return; }
    const upload = { name: 'handling.meta', bytes };
    setSource(upload);
    void runCheck(upload, vehicles);
  }

  const item: CheckItem | null = useMemo(
    () => check?.items.find((i) => i.name === picked && i.tunable) ?? null, [check, picked]);
  const shownItems = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    return (check?.items ?? []).filter((i) => !needle || i.name.toLowerCase().includes(needle));
  }, [check, filter]);
  const problem = formProblem(form, limits.handling_note_chars);
  const noteChars = noteLength(form.note);
  const hint = topSpeedHint(form.topSpeed, form.unit);

  async function tune(e: FormEvent) {
    e.preventDefault();
    if (running || !source || !item) return;
    setTuneError(null);
    if (problem) { setTuneError(problem); return; }
    if (!token) { setAuthMode('register'); return; }
    if (credits !== null && !covers(credits, trial, tuneCost, true)) {
      setShortfall(shortfallFor(tuneCost, paid, trial?.credits ?? 0, true));
      return;
    }
    const controller = new AbortController();
    abort.current = controller;
    setRunning({ written: false });
    setResult(null);
    trackEvent('action', `Handling: tune · ${form.preset}`);
    let opened = false;
    try {
      let outcome: 'done' | 'error' | null = null;
      const body = tuneBody(toBase64(source.bytes), source.name, item.name, form, tuneCost);
      for await (const evt of tuneHandling(body, () => { opened = true; }, controller.signal)) {
        if (evt.type === 'committed') setRunning({ written: true });
        else if (evt.type === 'done') {
          const delivered = tuneResult(evt.result);
          outcome = 'done';
          if (delivered) setResult(delivered);
          else setTuneError('The tune finished, but its result could not be shown. Open it under Recent tunes.');
          trackEvent('action', 'Handling: tune finished');
        } else if (evt.type === 'error') {
          outcome = 'error';
          setTuneError(typeof evt.message === 'string' ? evt.message : tuneErrorMessage(500, null));
          trackEvent('error', `Handling tune failed: ${typeof evt.category === 'string' ? evt.category : 'error'}`);
        }
      }
      if (outcome === null) setTuneError(tuneErrorMessage(null, null));
    } catch (err) {
      if (controller.signal.aborted) return;
      if (err instanceof ApiError) {
        const detail = err.body?.detail;
        if (err.status === 402) setShortfall(shortfallFor(tuneCost, paid, trial?.credits ?? 0, true));
        // The price moved since the page read it (a 409): show the server's.
        if (err.status === 409) reloadPrices();
        const refusal = guardRefusal(err.status, detail, Date.now());
        setTuneError(refusal?.message || tuneErrorMessage(err.status, err.body));
        trackEvent('error', `Handling tune refused: ${typeof detail?.error === 'string' ? detail.error : `HTTP ${err.status}`}`);
      } else {
        // The connection broke. A tune the server had taken may still finish there.
        setTuneError(opened ? tuneErrorMessage(null, null) : 'Could not reach the server. Nothing was charged.');
      }
    } finally {
      if (abort.current === controller) abort.current = null;
      setRunning(null);
      notifyCreditsChanged();
      loadRecent();
    }
  }

  const status = running ? tuneStatus(running.written) : null;
  const counted = check ? countedFindings(check) : [];
  const notes = check ? noteFindings(check) : [];
  const tunable = check ? check.items.filter((i) => i.tunable).length : 0;

  return (
    <article>
      <header className="relative overflow-hidden border-b border-line">
        <div
          className="pointer-events-none absolute inset-0"
          aria-hidden="true"
          style={{ background: 'radial-gradient(ellipse 70% 60% at 85% 0%, rgba(249,115,22,0.10), transparent 60%)' }}
        />
        <div className="page-narrow section-tight relative">
          <div className="eyebrow mb-4">Tool</div>
          <h1 className="h-page">FiveM Handling Tuner</h1>
          <p className="lead mt-5">
            Upload a vehicle's handling.meta and say how it should drive. You get the same file back with new
            values, and a list of every value that changed and why. Checking the file is free and needs no account;
            a tune costs {tunePriceText}.
          </p>
          <p className="mt-4 text-sm text-subtle">{HONESTY[0]}</p>
        </div>
      </header>

      <div className="page-narrow section-tight flex flex-col gap-12">
        <section aria-labelledby="handling-file">
          <h2 id="handling-file" className="h-section">1. Your handling.meta</h2>
          <div className="card mt-4 flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="mini-seg" role="group" aria-label="Input">
                <button type="button" aria-pressed={mode === 'file'} onClick={() => setMode('file')}>
                  <Icon name="upload" /> Upload the file
                </button>
                <button type="button" aria-pressed={mode === 'paste'} onClick={() => setMode('paste')}>
                  <Icon name="clipboard" /> Paste it
                </button>
              </div>
              <span className="text-xs text-subtle">Up to {sizeText(MAX_HANDLING_BYTES)}. Checked as soon as it is picked.</span>
            </div>

            {mode === 'file' ? (
              <div className="card-quiet !p-4 flex flex-col gap-3">
                <label htmlFor="handling-upload" className="text-sm text-muted">
                  The handling.meta from the vehicle's resource folder (often under <span className="mono">data/</span>).
                </label>
                <input
                  id="handling-upload"
                  type="file"
                  accept=".meta,.xml,text/xml,application/xml"
                  className="block text-sm text-muted file:mr-3 file:rounded-md file:border-0 file:bg-surface-3 file:px-3 file:py-1.5 file:text-sm file:text-ink"
                  onChange={(e) => { void pickHandling(e.target.files?.[0]); }}
                />
                {source && mode === 'file' && (
                  <p className="text-xs text-subtle mono">{source.name} · {sizeText(source.bytes.length)}</p>
                )}
              </div>
            ) : (
              <form className="flex flex-col gap-3" onSubmit={checkPasted} noValidate>
                <label htmlFor="handling-paste" className="sr-only">The contents of handling.meta</label>
                <textarea
                  id="handling-paste"
                  className="input-dark mono text-xs"
                  rows={pasted ? 12 : 5}
                  placeholder={'<?xml version="1.0" encoding="UTF-8"?>\n<CHandlingDataMgr>\n  <HandlingData>\n    <Item type="CHandlingData">\n      …'}
                  value={pasted}
                  onChange={(e) => setPasted(e.target.value)}
                  spellCheck={false}
                />
                <div>
                  <button type="submit" className="btn-outline" disabled={checking}>
                    <Icon name="check" /> {checking ? 'Checking…' : 'Check it'}
                  </button>
                </div>
              </form>
            )}

            <div className="card-quiet !p-4 flex flex-col gap-3">
              <label htmlFor="vehicles-upload" className="text-sm text-muted">
                <span className="font-medium text-ink">vehicles.meta</span> (optional). With it, the check lists every
                vehicle whose handlingId matches no handlingName here: the usual reason an edit "does nothing".
              </label>
              <input
                id="vehicles-upload"
                type="file"
                accept=".meta,.xml,text/xml,application/xml"
                className="block text-sm text-muted file:mr-3 file:rounded-md file:border-0 file:bg-surface-3 file:px-3 file:py-1.5 file:text-sm file:text-ink"
                onChange={(e) => { void pickVehicles(e.target.files?.[0]); }}
              />
              {vehicles && <p className="text-xs text-subtle mono">{vehicles.name} · {sizeText(vehicles.bytes.length)}</p>}
            </div>

            {checking && <p className="text-sm text-subtle" role="status">Checking the file…</p>}
            {checkError && <p role="alert" className="notice notice-error"><Icon name="warning" /> <span>{checkError}</span></p>}
            <p className="text-xs text-subtle">A check calls no AI and nothing of it is stored.</p>
          </div>
        </section>

        {check && (
          <section ref={checkRef} aria-labelledby="handling-check" className="scroll-mt-24">
            <h2 id="handling-check" className="h-section">Free check</h2>
            <div className="card mt-4 flex flex-col gap-4">
              <div className="flex flex-wrap items-center gap-3">
                <span className={`status-pill ${check.errors ? 'is-bad' : check.warnings ? 'is-warn' : 'is-ok'}`}>
                  <Icon name={check.errors ? 'warning' : 'check'} /> {summaryText(check)}
                </span>
                <span className="chip">{check.file.items} vehicle{check.file.items === 1 ? '' : 's'}</span>
                {check.vehicles && (
                  <span className="chip">vehicles.meta: {check.vehicles.matched} of {check.vehicles.models} matched</span>
                )}
              </div>
              <p className="text-xs text-subtle">
                {sizeText(check.file.bytes)} · {check.file.encoding} · {check.file.line_endings.toUpperCase()} line endings.
                A tune keeps all three.
              </p>
              {check.notes.map((n) => <p key={n} className="notice notice-accent text-sm"><Icon name="info" /> <span>{n}</span></p>)}

              {counted.length > 0 && (
                <div className="result">
                  <ul className="divide-y divide-line">
                    {counted.map((f, i) => <FindingRow key={`${f.rule}-${f.file}-${f.line}-${i}`} f={f} />)}
                  </ul>
                </div>
              )}
              {notes.length > 0 && (
                <details className="result">
                  <summary className="cursor-pointer px-4 py-3 text-sm text-subtle">
                    Notes ({notes.length}) — not counted above
                  </summary>
                  <ul className="divide-y divide-line border-t border-line">
                    {notes.map((f, i) => <FindingRow key={`${f.rule}-${f.line}-${i}`} f={f} />)}
                  </ul>
                </details>
              )}
              {check.errors === 0 && check.warnings === 0 && (
                <p className="text-sm text-muted">
                  None of the checks below matched. That is all it means: they read the file, not how the car drives.
                </p>
              )}
            </div>
          </section>
        )}

        {check && check.items.length > 0 && (
          <form className="flex flex-col gap-12" onSubmit={tune} noValidate>
            <section aria-labelledby="handling-pick">
              <h2 id="handling-pick" className="h-section">2. Pick the vehicle</h2>
              <div className="card mt-4 flex flex-col gap-3">
                {check.items.length > 8 && (
                  <div>
                    <label htmlFor="handling-filter" className="sr-only">Filter by handlingName</label>
                    <input id="handling-filter" className="input-dark !py-2 text-sm" placeholder="Filter by handlingName"
                           value={filter} onChange={(e) => setFilter(e.target.value)} spellCheck={false} autoComplete="off" />
                  </div>
                )}
                <ul className="flex max-h-[26rem] flex-col gap-2 overflow-y-auto" role="radiogroup" aria-label="Vehicle to tune">
                  {shownItems.map((i) => {
                    const on = i.tunable && picked === i.name;
                    return (
                      <li key={`${i.name}-${i.line}`}>
                        <button
                          type="button"
                          role="radio"
                          aria-checked={on}
                          disabled={!i.tunable}
                          onClick={() => { setPicked(i.name); setTuneError(null); }}
                          className={`flex w-full flex-col gap-1 rounded-xl border px-4 py-3 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${on ? 'border-accent bg-[var(--accent-soft)]' : 'border-line hover:border-[var(--line-strong)]'}`}
                        >
                          <span className="flex flex-wrap items-center gap-2">
                            <span className="mono text-sm font-medium text-ink">{i.name || '(no handlingName)'}</span>
                            <span className="mono text-xs text-faint">line {i.line}</span>
                          </span>
                          <span className="text-xs text-subtle">{i.tunable ? itemLine(i, form.unit) : `${i.class} · ${i.why_not}`}</span>
                        </button>
                      </li>
                    );
                  })}
                  {shownItems.length === 0 && <li className="text-sm text-subtle">No handlingName matches that filter.</li>}
                </ul>
                {tunable === 0 && (
                  <p className="notice notice-warn text-sm"><Icon name="warning" /> <span>No vehicle in this file can be tuned as it is. The check above says why.</span></p>
                )}
              </div>
            </section>

            {item && (
              <section aria-labelledby="handling-form">
                <h2 id="handling-form" className="h-section">3. How should {item.name} drive?</h2>
                <div className="card mt-4 flex flex-col gap-6">
                  <fieldset>
                    <legend className="field-label mb-2">Preset</legend>
                    <div className="flex flex-wrap gap-2">
                      {PRESETS.map((p) => (
                        <button key={p.key} type="button" className="fw-chip" aria-pressed={form.preset === p.key}
                                onClick={() => setForm((f) => ({ ...f, preset: p.key }))}>
                          {p.label}
                        </button>
                      ))}
                    </div>
                    <p className="mt-2 text-xs text-subtle">{PRESETS.find((p) => p.key === form.preset)?.text}</p>
                  </fieldset>

                  <fieldset className="flex flex-col gap-3">
                    <legend className="field-label mb-2">Against the car as it is now</legend>
                    {SLIDERS.map((s) => (
                      <ThreeWay key={s.key} id={s.key} label={s.label} value={form.sliders[s.key]}
                                onChange={(v) => setForm((f) => ({ ...f, sliders: { ...f.sliders, [s.key]: v } }))} />
                    ))}
                  </fieldset>

                  <div className="grid gap-6 sm:grid-cols-2">
                    <div>
                      <label htmlFor="handling-speed" className="field-label mb-2 block">Top speed target (optional)</label>
                      <div className="flex items-center gap-2">
                        <input id="handling-speed" className="input-dark !py-2 text-sm" inputMode="decimal" placeholder="none"
                               value={form.topSpeed} onChange={(e) => setForm((f) => ({ ...f, topSpeed: e.target.value }))}
                               aria-describedby="handling-speed-note" autoComplete="off" />
                        <div className="mini-seg shrink-0" role="group" aria-label="Speed unit">
                          <button type="button" aria-pressed={form.unit === 'kmh'} onClick={() => setForm((f) => ({ ...f, unit: 'kmh' }))}>km/h</button>
                          <button type="button" aria-pressed={form.unit === 'mph'} onClick={() => setForm((f) => ({ ...f, unit: 'mph' }))}>mph</button>
                        </div>
                      </div>
                      <p id="handling-speed-note" className="mt-2 text-xs text-subtle">
                        {hint ?? 'An approximate target, never an exact speed: drag, mass and gearing all move it.'}
                      </p>
                    </div>
                    <div>
                      <span id="handling-drive" className="field-label mb-2 block">Drivetrain</span>
                      <div className="mini-seg" role="group" aria-labelledby="handling-drive">
                        {DRIVETRAINS.map((d) => (
                          <button key={d.key} type="button" title={d.title} aria-pressed={form.drivetrain === d.key}
                                  onClick={() => setForm((f) => ({ ...f, drivetrain: d.key }))}>
                            {d.label}
                          </button>
                        ))}
                      </div>
                      <p className="mt-2 text-xs text-subtle">
                        {item.drivetrain ? `It is ${item.drivetrain} now.` : 'This item has no fDriveBiasFront value.'}
                      </p>
                    </div>
                  </div>

                  <div>
                    <label htmlFor="handling-note" className="field-label mb-2 block">Anything else (optional)</label>
                    <textarea id="handling-note" className="input-dark text-sm" rows={3} value={form.note}
                              placeholder="e.g. easy to catch when the rear steps out, not too twitchy at speed"
                              onChange={(e) => setForm((f) => ({ ...f, note: e.target.value }))} />
                    <p className={`mt-1 text-xs ${noteChars > limits.handling_note_chars ? 'text-red-300' : 'text-subtle'}`}>
                      {noteChars} / {limits.handling_note_chars}
                    </p>
                  </div>

                  {tuneError && <p role="alert" className="notice notice-error"><Icon name="warning" /> <span>{tuneError}</span></p>}

                  {status ? (
                    <div role="status">
                      <span className="chat-status"><span className="chat-dot" /> {status.label}</span>
                      <p className="text-xs text-subtle">{status.note}</p>
                    </div>
                  ) : (
                    <div className="flex flex-wrap items-center gap-4">
                      <button type="submit" className="btn-primary" disabled={checking}>
                        <Icon name="sliders" /> {token ? `Tune ${item.name}` : 'Sign up to tune it'}
                        <span className="mini-seg-cost"><Icon name="credits" />{tuneCost}</span>
                      </button>
                      <span className="text-xs text-subtle">
                        {v2 && token
                          ? `${usageLine(tuneCost, credits, { trial: trial?.credits })} Charged only when the tuned file is delivered.`
                          : <>
                            {tunePriceText}, charged only when the tuned file is delivered.
                            {token && credits !== null ? ` You have ${credits}${trial ? ` and ${trial.credits} trial` : ''}.` : ''}
                          </>}
                      </span>
                    </div>
                  )}
                </div>
              </section>
            )}
          </form>
        )}

        {tuneError && !item && <p role="alert" className="notice notice-error"><Icon name="warning" /> <span>{tuneError}</span></p>}

        {result && (
          <section ref={resultRef} aria-labelledby="handling-result" className="scroll-mt-24">
            <h2 id="handling-result" className="h-section">Your tuned file</h2>
            <div className="mt-4"><TuneResultCard result={result} /></div>
          </section>
        )}

        {recent.length > 0 && (
          <section aria-labelledby="handling-recent">
            <h2 id="handling-recent" className="h-section">Recent tunes</h2>
            <ul className="card mt-4 divide-y divide-line !p-0">
              {recent.map((t) => (
                <li key={t.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm">
                  <span className="min-w-0">
                    <span className="mono font-medium text-ink">{t.handling_name}</span>
                    <span className="text-subtle"> · {t.preset_label} · {t.file_name} · {formatShortDate(t.created_at)}</span>
                  </span>
                  <button type="button" className="btn-ghost btn-sm" onClick={() => openTune(t.id)}>Open</button>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section aria-labelledby="handling-how">
          <h2 id="handling-how" className="h-section">How a tune is made</h2>
          <p className="mt-4 text-muted leading-relaxed">
            The AI never writes your file. It is sent the picked vehicle's current values and your request, and it
            answers with a list: this field, from this value to that one, for this reason. RPForge then checks every
            line of that list. A field the tuner does not edit is dropped, a value outside its range is held to the
            range, and the sliding grip is never left above the peak grip. What passes is written into the
            value="" attributes of that one vehicle and nowhere else, so comments, spacing, line endings and every
            other vehicle in the file stay exactly as you uploaded them. Each value that was held or dropped is
            listed with the result.
          </p>
          <div className="mt-6 grid gap-4 sm:grid-cols-2">
            <div className="card !p-4">
              <h3 className="h-card">What a tune may change</h3>
              <ul className="mt-3 flex flex-col gap-1.5 text-sm text-muted">
                {TUNED_GROUPS.map((g) => <li key={g} className="flex gap-2"><span className="text-subtle"><Icon name="check" /></span><span>{g}</span></li>)}
              </ul>
            </div>
            <div className="card !p-4">
              <h3 className="h-card">What it never touches</h3>
              <ul className="mt-3 flex flex-col gap-1.5 text-sm text-muted">
                {NEVER_TUNED.map((g) => <li key={g} className="flex gap-2"><span className="text-subtle"><Icon name="ban" /></span><span className="mono text-xs leading-6">{g}</span></li>)}
              </ul>
              <p className="mt-3 text-xs text-subtle">Nor comments, other vehicles, or any field it does not know. It never adds a line.</p>
            </div>
          </div>
        </section>

        <section aria-labelledby="handling-checks">
          <h2 id="handling-checks" className="h-section scroll-mt-24">What the free check looks for</h2>
          <p className="mt-4 text-muted">
            Every check, with what it looks for. An error means the file, a vehicle or a value does not do what you
            expect; a warning is worth a look; a note is information and is not counted.
          </p>
          <dl className="mt-6 flex flex-col gap-4">
            {CHECKS.map((c) => (
              <div key={c.id} className="card !p-4">
                <dt className="rule-head flex flex-wrap items-center gap-2">
                  <span className={pillClass(c.severity)}>{c.severity}</span>
                  <span className="font-medium">{c.title}</span>
                  <span className="mono text-xs text-faint">{c.id}</span>
                </dt>
                <dd className="mt-2 text-sm text-muted leading-relaxed">{c.text}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section aria-labelledby="handling-not">
          <h2 id="handling-not" className="h-section">What it does not do</h2>
          <ul className="mt-4 flex flex-col gap-2.5">
            {[
              'It does not drive the car. Nothing here was run in the game, so a tune is a starting point for your own test drives.',
              'It does not promise a top speed. A target moves the top speed setting; drag, mass and gearing decide the rest, which is why every figure says approx.',
              'It does not edit flags, AI handling, sub-handling data, the number of gears or the handling name, and it does not add fields a vehicle does not have.',
              'It does not tune boats, aircraft, submarines or trailers. They are checked for structure and names only.',
              'It does not read .rpf archives or binary .meta files. Export the file as XML with OpenIV or CodeWalker first.',
            ].map((t) => (
              <li key={t} className="flex gap-3 text-muted leading-relaxed">
                <span className="mt-1 shrink-0 text-subtle"><Icon name="ban" /></span>
                <span>{t}</span>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="handling-faq">
          <h2 id="handling-faq" className="h-section">Frequently asked questions</h2>
          <div className="mt-6 flex flex-col gap-3">
            {handlingFaq(tuneCost).map((f) => (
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
            <li><Link to={CHECKER_PATH} className="link">Free FiveM Script Checker</Link></li>
            {LANDING_PAGES.map((p) => (
              <li key={p.path}><Link to={p.path} className="link">{LANDING_LINK_LABELS[p.path]}</Link></li>
            ))}
            <li><Link to="/scriptforge" className="link">ScriptForge</Link></li>
            <li><Link to="/pricing" className="link">Pricing</Link></li>
          </ul>
        </nav>
      </div>

      <AuthModal mode={authMode} onClose={() => setAuthMode(null)} onSwitchMode={setAuthMode} />
      <UpgradeModal
        open={shortfall !== null}
        required={shortfall?.required}
        balance={shortfall?.balance}
        trial={shortfall?.trial}
        trialOnly={shortfall?.trialOnly}
        oneBucket={shortfall?.oneBucket}
        onClose={() => setShortfall(null)}
      />
    </article>
  );
}
