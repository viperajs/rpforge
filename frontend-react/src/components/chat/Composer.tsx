import { useEffect, useRef, useState } from 'react';
import Icon from '../Icon';
import { FrameworkChips, type Framework } from '../FrameworkPicker';
import { useToast } from '../../lib/toast';
import { convertTier, countFileBlocks, MAX_CONVERT_CHARS, zipToBlocks } from '../../lib/chat';
import { creditsText, SCRIPT_TIERS } from '../../lib/scriptforge';
import type { ModelTiers } from '../../types';

export type ComposerMode = 'build' | 'convert';
type Tier = (typeof SCRIPT_TIERS)[number];

interface Props {
  mode: ComposerMode;
  onMode: (m: ComposerMode) => void;
  framework: Framework;
  onFramework: (f: Framework) => void;
  tier: Tier;
  onTier: (t: Tier) => void;
  tiers: ModelTiers | null;
  planOn: boolean;
  onPlanOn: (on: boolean) => void;
  /** Free plans left (both windows), null when unknown. */
  plansLeft: number | null;
  text: string;
  onText: (t: string) => void;
  /** The thread already has a build — a message is then a change to it. */
  hasBuild: boolean;
  busy: boolean;
  /** A paid build/convert is still running in this thread elsewhere. */
  paidLocked: boolean;
  /** Send is blocked on credits (the page shows why above the composer). */
  blocked: boolean;
  /** Each resolves true once the server accepted the turn; false gives the
   * user their input back (sign-in needed, too few credits, plan limit…). */
  onSend: (text: string) => Promise<boolean>;
  onConvert: (code: string, from: Framework, note: string, cost: number, tierKey: string) => Promise<boolean>;
}

/** Bottom input. Above it, the controls a message uses: framework, model and
 * the Plan switch — or, in Convert mode, From → To. The send button always
 * says what it costs before anything is sent. */
export default function Composer(p: Props) {
  const { show } = useToast();
  const [code, setCode] = useState<string | null>(null);
  const [codeLabel, setCodeLabel] = useState('');
  const [pasting, setPasting] = useState(false);
  // No default: converting from the wrong framework is charged all the same,
  // so the source is always the user's explicit pick.
  const [from, setFrom] = useState<Framework | null>(null);
  const [controlsOpen, setControlsOpen] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  // Read after an await, to see whether the user typed/attached again since.
  const codeRef = useRef(code);
  codeRef.current = code;
  const textRef = useRef(p.text);
  textRef.current = p.text;

  const converting = p.mode === 'convert';
  // Convert needs From picked, so its controls open even where they fold away.
  useEffect(() => { if (converting) setControlsOpen(true); }, [converting]);
  const hasCode = !!code && code.trim().length > 0;
  const convertKey = hasCode ? convertTier(code!) : null;
  const convertCost = convertKey ? p.tiers?.[convertKey]?.credits ?? null : null;
  const cost = p.tiers?.[p.tier]?.credits ?? null;
  const planning = !converting && p.planOn;

  const canSend = !p.busy && (converting
    ? hasCode && !!from && from !== p.framework && !p.paidLocked && convertCost !== null && !p.blocked
    : p.text.trim().length >= 3 && (planning ? p.plansLeft !== 0 : cost !== null && !p.paidLocked && !p.blocked));

  const sendLabel = converting
    ? `Convert to ${p.framework}${convertCost !== null ? ` · ${creditsText(convertCost)}` : ''}`
    : planning ? 'Plan · free'
    : `${p.hasBuild ? 'Update' : 'Generate'} · ${cost !== null ? creditsText(cost) : '…'}`;

  function autoGrow() {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }

  function clearCode() {
    setCode(null);
    setCodeLabel('');
    setPasting(false);
  }

  async function submit() {
    if (!canSend) return;
    const snapshot = { text: p.text, code, codeLabel, pasting };
    p.onText('');
    requestAnimationFrame(autoGrow);
    let accepted: boolean;
    if (converting) {
      clearCode();
      accepted = await p.onConvert(snapshot.code!, from!, snapshot.text.trim(), convertCost!, convertKey!);
    } else {
      accepted = await p.onSend(snapshot.text.trim());
    }
    if (accepted) return;
    // Nothing was sent — hand the input back, unless they've typed or
    // attached something new in the meantime.
    if (!textRef.current) {
      p.onText(snapshot.text);
      requestAnimationFrame(autoGrow);
    }
    if (snapshot.code !== null && codeRef.current === null) {
      setCode(snapshot.code);
      setCodeLabel(snapshot.codeLabel);
      setPasting(snapshot.pasting);
    }
  }

  async function onFile(file: File) {
    try {
      if (file.name.toLowerCase().endsWith('.zip')) {
        const { code: blocks, count, tooLarge } = await zipToBlocks(file);
        if (!count) { show('No supported code files found in that zip.', 'error'); return; }
        if (tooLarge) { show(`That resource is too large to convert in one go (max ${MAX_CONVERT_CHARS.toLocaleString()} characters).`, 'error'); return; }
        setCode(blocks);
        setCodeLabel(`${file.name} · ${count} ${count === 1 ? 'file' : 'files'}`);
      } else {
        const text = await file.text();
        if (text.length > MAX_CONVERT_CHARS) { show('That file is too large to convert.', 'error'); return; }
        setCode(text);
        setCodeLabel(file.name);
      }
      setPasting(false);
    } catch {
      show("Couldn't read that file. Is it a valid .zip?", 'error');
    }
  }

  const tierLabel = p.tiers?.[p.tier]?.label ?? p.tier;
  const summary = converting
    ? `${from ?? 'From ?'} → ${p.framework}`
    : `${tierLabel} · ${cost !== null ? creditsText(cost) : '…'} · Plan ${p.planOn ? 'on' : 'off'}`;

  return (
    <form className="chat-composer" onSubmit={(e) => { e.preventDefault(); void submit(); }}>
      {!converting && (
        // The framework is the one choice that is always on screen, on every width.
        <div className="composer-fw">
          <span className="composer-label hidden md:inline">Framework</span>
          <FrameworkChips value={p.framework} onChange={p.onFramework} label="Framework" />
        </div>
      )}

      {/* Below md the rest folds into one summary row to keep the thread visible. */}
      <button
        type="button"
        className="composer-summary md:hidden"
        aria-expanded={controlsOpen}
        aria-controls="composer-controls"
        onClick={() => setControlsOpen((v) => !v)}
      >
        <Icon name="sliders" /> <span className="truncate">{summary}</span>
        <svg className={`ml-auto transition-transform ${controlsOpen ? 'rotate-180' : ''}`} width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true"><path d="m6 15 6-6 6 6" /></svg>
      </button>

      <div id="composer-controls" className={`composer-controls ${controlsOpen ? 'is-open' : ''}`}>
        {converting ? (
          <>
            <div className="composer-control">
              <span className="composer-label">From</span>
              <FrameworkChips value={from} onChange={setFrom} label="Convert from" />
            </div>
            <div className="composer-control">
              <span className="composer-label">To</span>
              <FrameworkChips value={p.framework} onChange={p.onFramework} label="Convert to" disabled={from ? [from] : []} />
            </div>
          </>
        ) : (
          <div className="composer-control composer-control-row">
            <div className="mini-seg" role="group" aria-label="Model">
              {SCRIPT_TIERS.filter((key) => !p.tiers || p.tiers[key]).map((key) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={p.tier === key}
                  title={p.tiers?.[key] ? `${p.tiers[key].label} · ${creditsText(p.tiers[key].credits)} per message` : undefined}
                  onClick={() => p.onTier(key)}
                >
                  {p.tiers?.[key]?.label ?? key}
                  <span className="mini-seg-cost">
                    <Icon name="credits" />{p.tiers?.[key] ? p.tiers[key].credits : '…'}
                    <span className="sr-only"> {p.tiers?.[key]?.credits === 1 ? 'credit' : 'credits'}</span>
                  </span>
                </button>
              ))}
            </div>
            <label className="plan-toggle">
              <button
                type="button"
                role="switch"
                aria-checked={p.planOn}
                className="switch"
                onClick={() => p.onPlanOn(!p.planOn)}
              />
              <span>
                Plan <span className="text-subtle">· free{p.plansLeft !== null ? `, ${p.plansLeft} left` : ''}</span>
              </span>
            </label>
          </div>
        )}
      </div>

      {converting && (
        pasting ? (
          <textarea
            className="chat-paste"
            rows={6}
            maxLength={MAX_CONVERT_CHARS}
            placeholder="-- paste one file here"
            value={code ?? ''}
            onChange={(e) => { setCode(e.target.value); setCodeLabel('Pasted code'); }}
            aria-label="Paste code"
          />
        ) : hasCode ? (
          <div className="chat-attachment">
            <Icon name="archive" /> <span className="truncate flex-1">{codeLabel}</span>
            <span className="text-xs text-subtle whitespace-nowrap">{countFileBlocks(code!) >= 2 ? 'Whole resource' : 'Single file'}</span>
            <button type="button" className="chat-icon-btn" onClick={clearCode}><Icon name="close" /> Remove</button>
          </div>
        ) : (
          <div className="chat-attach-row">
            <button type="button" className="btn-outline btn-sm" disabled={p.busy} onClick={() => fileRef.current?.click()}>
              <Icon name="paperclip" /> Attach .zip
            </button>
            <button type="button" className="chat-icon-btn" disabled={p.busy} onClick={() => { setPasting(true); setCode(''); setCodeLabel('Pasted code'); }}>
              or paste a single file
            </button>
          </div>
        )
      )}
      <input ref={fileRef} type="file" accept=".zip,.lua,.js" className="hidden" onChange={(e) => {
        const f = e.target.files?.[0];
        e.target.value = '';
        if (f) void onFile(f);
      }} />

      <textarea
        ref={inputRef}
        rows={converting ? 1 : 2}
        className="chat-input"
        value={p.text}
        maxLength={converting ? 2000 : 6000}
        placeholder={converting ? 'Anything to keep in mind? (optional)'
          : p.hasBuild ? 'Ask for a change, e.g. "add a config option for the cooldown"'
          : 'Describe your script — English or Bulgarian'}
        aria-label={converting ? 'Note for the conversion' : 'Message'}
        onChange={(e) => { p.onText(e.target.value); autoGrow(); }}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            void submit();
          }
        }}
      />

      <div className="chat-composer-bar">
        <div className="mode-toggle" role="group" aria-label="Mode">
          <button type="button" aria-pressed={!converting} disabled={p.busy} onClick={() => p.onMode('build')}>
            <Icon name="sparkles" /> Generate
          </button>
          <button type="button" aria-pressed={converting} disabled={p.busy} onClick={() => p.onMode('convert')}>
            <Icon name="convert" /> Convert
          </button>
        </div>
        <button type="submit" className="btn-primary btn-sm" disabled={!canSend}>
          {sendLabel}
        </button>
      </div>

      {converting && !hasCode && !pasting && <p className="chat-hint">Convert rewrites a script for another framework. Attach the resource, pick From and To.</p>}
      {converting && hasCode && !from && <p className="chat-warning">Pick the framework the code is written for (From).</p>}
      {converting && p.tiers?.standard && p.tiers?.advanced && (
        <p className="chat-hint">A single file costs {creditsText(p.tiers.standard.credits)}; a whole resource runs on {p.tiers.advanced.label} and costs {creditsText(p.tiers.advanced.credits)}.</p>
      )}
      {!converting && planning && p.plansLeft === 0 && <p className="chat-warning">No free plans left for now — turn Plan off to generate directly.</p>}
      {p.paidLocked && <p className="chat-warning">A build is still running in this chat.</p>}
    </form>
  );
}
