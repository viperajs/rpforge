// RP Forge's own screens, rebuilt with the site's markup and its stylesheet
// (frontend-react/src/index.css, imported as is): the same class names and
// structure as components/chat/*, FrameworkPicker and pages/ScriptChecker,
// with the state a moment of the video needs. Where a part is the site's own
// pure component (Icon, DiffView, CodeLines) it is imported, not copied.
import type { CSSProperties, ReactNode } from 'react';
import { Easing, Img, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import Icon from '../../../../frontend-react/src/components/Icon';
import DiffView from '../../../../frontend-react/src/components/chat/DiffView';
import { CodeLines } from '../../../../frontend-react/src/components/home/code';
import {
  backdoorFindings, backdoorVerdict, groupFindings, noteFindings, summaryText,
  type CheckFinding, type CheckResult,
} from '../../../../frontend-react/src/lib/scriptChecker';

export { Icon, DiffView, CodeLines };

export type Fw = 'QBCore' | 'ESX' | 'Qbox' | 'Standalone';
export const FRAMEWORKS: Fw[] = ['QBCore', 'ESX', 'Qbox', 'Standalone'];
const LOGO: Partial<Record<Fw, string>> = { QBCore: 'brand/qbcore.png', ESX: 'brand/esx.png', Qbox: 'brand/qbox.png' };
const LOGO_BG: Partial<Record<Fw, string>> = { Qbox: '#f4f1ea' };

/** FrameworkPicker's FrameworkMark: the framework's logo, Standalone a drawn mark. */
export function FwMark({ fw, size = 26 }: { fw: Fw; size?: number }) {
  const src = LOGO[fw];
  if (src) {
    return (
      <Img src={staticFile(src)} width={size} height={size} className="inline-block flex-shrink-0 object-cover"
        style={{ width: size, height: size, borderRadius: Math.max(4, Math.round(size * 0.24)), background: LOGO_BG[fw] }} />
    );
  }
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="#a78bfa" strokeWidth={1.6} strokeLinecap="round" className="flex-shrink-0">
      <circle cx="12" cy="12" r="3.6" />
      <circle cx="12" cy="12" r="8.6" strokeDasharray="2.4 3" />
    </svg>
  );
}

/** FrameworkPicker's FrameworkChips. */
export function FwChips({ value, glow }: { value: Fw | null; glow?: Fw | null }) {
  return (
    <div role="group" className="fw-chips flex flex-wrap gap-1.5">
      {FRAMEWORKS.map((fw) => (
        <button key={fw} type="button" className="fw-chip" aria-pressed={value === fw}
          style={glow === fw ? { boxShadow: '0 0 0 3px rgba(249,115,22,0.35), 0 0 24px rgba(249,115,22,0.5)' } : undefined}>
          <FwMark fw={fw} size={16} />
          {fw}
        </button>
      ))}
    </div>
  );
}

/** BrandMark: the anvil mark, twice as wide as tall. */
export function BrandMark({ height = 22 }: { height?: number }) {
  return <Img src={staticFile('brand/logo-mark.png')} className="flex-shrink-0" style={{ width: height * 2, height }} />;
}

/** The site's wordmark: "RP" in ink, "Forge" in the gradient. */
export function Wordmark({ size }: { size: number }) {
  return (
    <span style={{ fontFamily: 'Outfit, system-ui, sans-serif', fontWeight: 800, fontSize: size, letterSpacing: '-0.03em', lineHeight: 1 }}>
      <span style={{ color: '#f0f0f5' }}>RP</span>
      <span className="text-gradient">Forge</span>
    </span>
  );
}

/** Renders the site's UI at its own CSS size, scaled to the video. */
export function UI({ width, scale, children, style, origin = 'top left' }: {
  width: number; scale: number; children: ReactNode; style?: CSSProperties; origin?: string;
}) {
  return (
    <div style={{ width, transform: `scale(${scale})`, transformOrigin: origin, ...style }}>
      {children}
    </div>
  );
}

/** MessageList's AssistantRow: the mark, then what it wrote. */
export function AssistantRow({ children }: { children: ReactNode }) {
  return (
    <div className="chat-row">
      <span className="chat-avatar" aria-hidden="true"><BrandMark height={10} /></span>
      {children}
    </div>
  );
}

export function UserBubble({ children }: { children: ReactNode }) {
  return (
    <div className="chat-row chat-row-user">
      <div className="chat-bubble-user">{children}</div>
    </div>
  );
}

/** A blinking text caret, as the home replay's. */
export function Caret({ frame }: { frame: number }) {
  return <span className="replay-caret" style={{ opacity: Math.floor(frame / 15) % 2 === 0 ? 1 : 0, animation: 'none' }} />;
}

export type Mode = 'build' | 'convert' | 'fix';

/** components/chat/Composer, desktop layout. The model selector (it shows each
 * tier's price) is left out: the video names no prices. */
export function Composer(p: {
  mode: Mode;
  framework: Fw | null;
  text: string;
  placeholder?: string;
  caret?: number | null;
  planOn?: boolean;
  /** The Plan switch's knob, 0 off to 1 on (the site slides it in 0.18 s). */
  planK?: number;
  showPlan?: boolean;
  sendLabel: string;
  sendPressed?: boolean;
  dropping?: boolean;
  shots?: { src: string; caption: string[] }[];
  fixZip?: { label: string; summary: string } | null;
  detected?: string | null;
  errorText?: string;
  from?: Fw | null;
  /** Convert mode: the attached resource ("name.zip · N files", "Whole resource"). */
  convertZip?: { label: string; kind: string } | null;
  /** Convert mode: a To chip lit up. */
  toGlow?: Fw | null;
  /** data-probe name for the send button (src/lib/focus.tsx). */
  probe?: string;
  sendGlow?: boolean;
}) {
  const converting = p.mode === 'convert';
  const fixing = p.mode === 'fix';
  return (
    <form className={`chat-composer ${p.dropping ? 'is-dropping' : ''}`} onSubmit={(e) => e.preventDefault()}>
      {p.dropping && (
        <div className="chat-drop-hint"><Icon name="image" />Drop a screenshot to attach it</div>
      )}
      {!converting && (
        <div className="composer-fw">
          <span className="composer-label hidden md:inline">Framework</span>
          <FwChips value={p.framework} />
        </div>
      )}
      {fixing && p.detected && <p className="chat-hint !mt-0 mb-2">{p.detected}</p>}
      {(converting || p.showPlan) && (
        <div className="composer-controls is-open">
          {converting ? (
            <>
              <div className="composer-control">
                <span className="composer-label">From</span>
                <FwChips value={p.from ?? null} />
              </div>
              <div className="composer-control">
                <span className="composer-label">To</span>
                <FwChips value={p.framework} glow={p.toGlow} />
              </div>
            </>
          ) : (
            <div className="composer-control composer-control-row">
              <label className="plan-toggle">
                <button type="button" role="switch" aria-checked={!!p.planOn} className="switch"
                  style={{ ['--knob' as string]: p.planK ?? (p.planOn ? 1 : 0) } as CSSProperties} />
                <span>Plan <span className="text-subtle">· free</span></span>
              </label>
            </div>
          )}
        </div>
      )}
      {converting && (p.convertZip ? (
        <div className="chat-attachment">
          <Icon name="archive" /> <span className="truncate flex-1">{p.convertZip.label}</span>
          <span className="text-xs text-subtle whitespace-nowrap">{p.convertZip.kind}</span>
          <button type="button" className="chat-icon-btn"><Icon name="close" /> Remove</button>
        </div>
      ) : (
        <div className="chat-attach-row">
          <button type="button" className="btn-outline btn-sm"><Icon name="paperclip" /> Attach .zip</button>
          <button type="button" className="chat-icon-btn">or paste a single file</button>
        </div>
      ))}
      {fixing && (
        <>
          {p.fixZip ? (
            <div className="chat-attachment">
              <Icon name="archive" />
              <span className="min-w-0 flex-1">
                <span className="block truncate">{p.fixZip.label}</span>
                <span className="block text-xs text-subtle">{p.fixZip.summary}</span>
              </span>
              <button type="button" className="chat-icon-btn"><Icon name="close" /> Remove</button>
            </div>
          ) : (
            <div className="chat-attach-row">
              <button type="button" className="btn-outline btn-sm"><Icon name="paperclip" /> Attach the resource (.zip)</button>
              <button type="button" className="chat-icon-btn">or paste its files</button>
            </div>
          )}
          <div className="chat-paste chat-error-input" style={{ whiteSpace: 'pre-wrap', minHeight: '5.4em', overflow: 'hidden' }}>
            {p.errorText
              ? <span style={{ color: '#fca5a5' }}>{p.errorText}</span>
              : <span className="text-subtle">Paste the console error — the red text from your server console or F8 (required)</span>}
          </div>
        </>
      )}
      {p.shots && p.shots.length > 0 && (
        <div className="chat-shots">
          {p.shots.map((s) => (
            <figure key={s.src} className="chat-shot">
              <Img src={staticFile(s.src)} />
              <figcaption className="chat-shot-size"><span>{s.caption.map((l) => <span key={l} className="block">{l}</span>)}</span></figcaption>
              <button type="button" className="chat-shot-remove"><Icon name="close" /></button>
            </figure>
          ))}
        </div>
      )}
      <div className="chat-input" style={{ whiteSpace: 'pre-wrap', minHeight: converting || fixing ? '1.6em' : '3.2em' }}>
        {p.text ? <>{p.text}{p.caret != null && <Caret frame={p.caret} />}</> : (
          <>{p.caret != null && <Caret frame={p.caret} />}<span className="text-subtle">{p.placeholder}</span></>
        )}
      </div>
      <div className="chat-composer-bar">
        <div className="composer-modes">
          <div className="mode-toggle" role="group">
            <button type="button" aria-pressed={p.mode === 'build'}><Icon name="sparkles" /> Generate</button>
            <button type="button" aria-pressed={converting}><Icon name="convert" /> Convert</button>
            <button type="button" aria-pressed={fixing}><Icon name="wrench" /> Fix</button>
          </div>
          {p.mode === 'build' && (
            <button type="button" className="chat-icon-btn composer-shot"><Icon name="image" /> <span>Screenshot</span></button>
          )}
        </div>
        <div className="composer-send">
          <button type="submit" className="btn-primary btn-sm" data-probe={p.probe}
            style={{
              transform: p.sendPressed ? 'scale(0.94)' : undefined,
              boxShadow: p.sendGlow ? '0 0 0 4px rgba(249,115,22,0.3), 0 10px 34px -8px rgba(249,115,22,1)' : undefined,
            }}>
            {p.sendLabel}
          </button>
        </div>
      </div>
    </form>
  );
}

/** MessageList's PlanCard with Generate and Edit (the active plan). */
export function PlanCard({ body, generateLabel = 'Generate', pressed, freeGlow, maxHeight, probe }: {
  body: string; generateLabel?: string; pressed?: boolean; freeGlow?: number; maxHeight?: number; probe?: string;
}) {
  return (
    <AssistantRow>
      <div className="chat-plan-card" style={{ flex: 1, minWidth: 0 }}>
        <div className="chat-plan-head">
          <span className="badge badge-amber">Plan</span>
          <span className="text-xs text-subtle" style={freeGlow ? { color: `rgba(253,186,116,${0.6 + 0.4 * freeGlow})`, textShadow: `0 0 ${12 * freeGlow}px rgba(249,115,22,0.9)` } : undefined}>
            Free · edit it or generate it
          </span>
        </div>
        <div className="chat-plan" style={maxHeight ? { maxHeight, overflow: 'hidden', WebkitMaskImage: 'linear-gradient(to bottom, black 75%, transparent)', maskImage: 'linear-gradient(to bottom, black 75%, transparent)' } : undefined}>
          {body}
        </div>
        <div className="mt-4">
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="btn-primary btn-sm" data-probe={probe} style={{ transform: pressed ? 'scale(0.93)' : undefined }}>
              <Icon name="sparkles" /> {generateLabel}
            </button>
            <button type="button" className="btn-ghost btn-sm"><Icon name="pencil" /> Edit</button>
          </div>
          <p className="text-xs text-subtle mt-2">Want something different? Edit it, or type a change below — plans are free.</p>
        </div>
      </div>
    </AssistantRow>
  );
}

const PULSE_EASE = Easing.bezier(0.42, 0, 0.58, 1);

/** The chat's status dot (.chat-dot) with the site's chat-pulse keyframes —
 * 1.2 s, opacity 0.35 → 1 → 0.35, ease-in-out — worked out from the frame. */
export function ChatDot() {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = ((frame / fps) % 1.2) / 1.2;
  const k = PULSE_EASE(t < 0.5 ? t / 0.5 : (t - 0.5) / 0.5);
  return <span className="chat-dot" style={{ opacity: t < 0.5 ? 0.35 + 0.65 * k : 1 - 0.65 * k }} />;
}

/** MessageList's StreamingRow for a build: status, the files so far, the note. */
export function StreamingRow({ label, files, tail, note }: {
  label: string; files: { name: string; done: boolean; lines?: number }[]; tail?: ReactNode; note?: string;
}) {
  return (
    <AssistantRow>
      <div className="chat-assistant">
        <div className="chat-status"><ChatDot /> {label}</div>
        {files.length > 0 && (
          <ul className="chat-file-progress">
            {files.map((f) => (
              <li key={f.name} className="flex items-center gap-2" data-state={f.done ? 'done' : 'writing'}>
                <Icon name={f.done ? 'check' : 'code'} /> <span>{f.name}</span>
              </li>
            ))}
          </ul>
        )}
        {tail}
        {note && <p className="text-xs text-subtle mt-3">{note}</p>}
      </div>
    </AssistantRow>
  );
}

const STAGE_ICON = { passed: 'check', warn: 'warning', failed: 'close' } as const;
export const STAGE_LABEL: Record<string, string> = {
  validation: 'Static validation', lint: 'Lint', security: 'Security rules', nui: 'NUI wiring',
  manifest: 'Manifest & framework', boot: 'FXServer boot',
};

/** VerificationPanel, closed: the verdict and every stage that ran. */
export function ChecksPanel({ stages, clean = true }: { stages: { id: string; status: string }[]; clean?: boolean }) {
  return (
    <div className={`chat-verify ${clean ? 'is-clean' : 'is-high'}`}>
      <button type="button" className="chat-verify-head">
        <span className="chat-verify-title"><Icon name="shield" />Automated checks</span>
        <span className="chat-verify-chips">
          {clean && <span className="sev-chip sev-clean">No issues found</span>}
          <span className="chat-verify-toggle">Details</span>
        </span>
      </button>
      <ul className="chat-verify-marks">
        {stages.filter((s) => s.status !== 'skipped').map((s) => (
          <li key={s.id} className="stage-mark" data-status={s.status}>
            <Icon name={STAGE_ICON[s.status as keyof typeof STAGE_ICON] ?? 'check'} />
            {STAGE_LABEL[s.id] ?? s.id}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The home replay's stage list: waiting, checking, passed. */
export function ReplayStages({ stages }: { stages: { id: string; view: 'waiting' | 'running' | 'passed' }[] }) {
  const word = { waiting: 'waiting', running: 'checking', passed: 'passed' };
  return (
    <ul className="replay-stages">
      {stages.map((s) => (
        <li key={s.id} data-view={s.view}>
          <span className="stage-word">{word[s.view]}</span>
          {STAGE_LABEL[s.id]}
        </li>
      ))}
    </ul>
  );
}

/** FilesCard's head: title, framework, file count, folder, download. */
export function ResultHead({ title, framework, files, folder, glow }: { title: string; framework: Fw; files: number; folder: string; glow?: number }) {
  return (
    <div className="result-head">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="h-card truncate">{title}</h3>
          <span className={`fw-badge fw-${framework.toLowerCase()}`}>{framework}</span>
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-subtle">
          <span>{files} files</span>
          <span className="mono">resources/{folder}</span>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn-primary btn-sm" style={glow ? { boxShadow: `0 0 0 ${4 * glow}px rgba(249,115,22,0.3), 0 10px ${34 * glow}px -6px rgba(249,115,22,1)` } : undefined}>
          <Icon name="download" /> Download .zip
        </button>
      </div>
    </div>
  );
}

export function FileTabs({ names, active }: { names: string[]; active: number }) {
  return (
    <div className="result-tabs" role="tablist">
      {names.map((n, i) => (
        <button key={n} type="button" role="tab" aria-selected={i === active} className={`chat-file-tab ${i === active ? 'is-active' : ''}`}>{n}</button>
      ))}
    </div>
  );
}

/** pages/ScriptChecker's FindingRow. `lit` warms its background, `k` (0..1) is its entrance. */
export function FindingRow({ f, lit = 0, k = 1, focus }: { f: CheckFinding; lit?: number; k?: number; focus?: string }) {
  const pill = f.severity === 'error' ? 'status-pill is-bad' : f.severity === 'warning' ? 'status-pill is-warn' : 'status-pill';
  return (
    <li className="flex flex-col gap-1 px-4 py-3 text-sm" data-focus={focus} style={{
      background: lit ? `rgba(249,115,22,${0.12 * lit})` : undefined,
      boxShadow: lit ? `inset 3px 0 0 rgba(249,115,22,${lit})` : undefined,
      opacity: Math.min(1, k * 1.6), transform: `translateX(${(1 - k) * -40}px)`,
    }}>
      <div className="flex flex-wrap items-center gap-2">
        <span className={pill}>{f.severity}</span>
        <span className="mono text-xs text-subtle" style={lit ? { color: `rgba(253,186,116,${0.6 + 0.4 * lit})` } : undefined}>{f.file ?? 'resource'}{f.line ? `:${f.line}` : ''}</span>
        <span className="mono text-xs text-faint">{f.rule}</span>
      </div>
      <p className="text-muted">{f.message}</p>
      <p className="text-subtle"><span className="font-medium text-text">Fix:</span> {f.fix}</p>
    </li>
  );
}

/** pages/ScriptChecker's result section, built with the page's own helpers.
 * `shown` is how many finding rows are in (in the page's order); `lit` their glow. */
export function CheckerResult({ result, shown = Infinity, rowK = () => 1, lit = () => 0 }: {
  result: CheckResult; shown?: number; rowK?: (i: number) => number; lit?: (i: number) => number;
}) {
  const verdict = backdoorVerdict(result);
  const found = backdoorFindings(result);
  const groups = groupFindings(result, false);
  const notes = noteFindings(result);
  let n = 0;
  // Every row is laid out from the start (no jumps as they come in); `shown` and rowK only fade them in.
  const row = (f: CheckFinding, key: string) => {
    const i = n++;
    return <FindingRow key={key} f={f} k={i < shown ? rowK(i) : 0} lit={lit(i)} focus={`row${i}`} />;
  };
  const tone = verdict.found ? 'is-bad' : verdict.scanned ? 'is-ok' : '';
  return (
    <div className="card flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3" data-focus="summary">
        <span className="chip">Framework: {result.framework}</span>
        <span className={`status-pill ${result.errors ? 'is-bad' : result.warnings ? 'is-warn' : 'is-ok'}`}>
          <Icon name={result.errors ? 'warning' : 'check'} /> {summaryText(result)}
        </span>
      </div>
      <p className="text-xs text-subtle">{result.framework_reason}. {result.checked.length} file{result.checked.length === 1 ? '' : 's'} checked.</p>
      <div className="result" role="group">
        <div className="flex flex-col gap-1.5 px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-sm font-medium"><Icon name="shield" /> Backdoor check</h3>
            <span className={`status-pill ${tone}`}>
              <Icon name={verdict.found ? 'warning' : verdict.scanned ? 'check' : 'info'} /> {verdict.title}
            </span>
          </div>
          <p className="text-xs text-subtle leading-relaxed">{verdict.text}</p>
        </div>
        {found.length > 0 && (
          <ul className="divide-y divide-line border-t border-line">
            {found.map((f, i) => row(f, `b${i}`))}
          </ul>
        )}
      </div>
      {groups.map((group) => (
        <div key={group.file} className="result">
          <div className="flex items-center gap-2 border-b border-line px-4 py-3">
            <Icon name="code" />
            <span className="mono truncate text-xs text-subtle">{group.file}</span>
          </div>
          <ul className="divide-y divide-line">
            {group.findings.map((f, i) => row(f, `${group.file}${i}`))}
          </ul>
        </div>
      ))}
      {notes.length > 0 && (
        <details className="result">
          <summary className="cursor-pointer px-4 py-3 text-sm text-subtle">
            Minor notes ({notes.length}) — not counted above; official resources have these too
          </summary>
        </details>
      )}
    </div>
  );
}

/** components/chat/FixCard for a fix delivered in this tab (no generation id
 * shown, so no ID line, bug link or rating): head, What was wrong / What I
 * changed, the checks, the changed files' tabs and the open file's diff.
 * `lit` lights a part ('wrong' | 'changed' | 'checks'), 0..1. */
export function FixResult({ title, framework, kept, wrong, changed, stages, changes, open = 0, lit = {}, diffLines, stacked = false }: {
  title: string; framework: Fw; kept: string;
  wrong: string[]; changed: string[];
  stages: { id: string; status: string }[];
  changes: { name: string; diff: string; added: number; removed: number; status: string }[];
  open?: number;
  lit?: { wrong?: number; changed?: number; checks?: number; diff?: number };
  /** Show only the diff's first N lines (an animation reveals it). */
  diffLines?: number;
  /** The summary in one column, as the card lays it out below 768px
   * (index.css .fix-summary); the media query reads the video's width. */
  stacked?: boolean;
}) {
  const glow = (k = 0): CSSProperties | undefined => (k > 0 ? {
    background: `rgba(249,115,22,${0.12 * k})`, borderRadius: 10, boxShadow: `inset 3px 0 0 rgba(249,115,22,${k})`,
    margin: '-6px -10px', padding: '6px 10px',
  } : undefined);
  const openChange = changes[open];
  const diff = diffLines === undefined ? openChange.diff : openChange.diff.split('\n').slice(0, diffLines).join('\n');
  return (
    <div className="result">
      <div className="result-head">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="badge badge-green"><Icon name="wrench" /> Fixed</span>
            <h3 className="h-card truncate">{title}</h3>
            <span className={`fw-badge fw-${framework.toLowerCase()}`}>{framework}</span>
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-subtle">
            <span>{changes.length} file{changes.length === 1 ? '' : 's'} changed</span>
            {kept && <span>{kept} left exactly as they were</span>}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn-primary btn-sm"><Icon name="download" /> Download fixed resource</button>
          <button type="button" className="btn-outline btn-sm">Changed files only</button>
        </div>
      </div>
      <div className="fix-summary" data-focus="summary" style={stacked ? { gridTemplateColumns: '1fr' } : undefined}>
        <section data-focus="wrong" style={glow(lit.wrong)}>
          <h4 style={lit.wrong ? { color: `rgba(253,186,116,${0.5 + 0.5 * lit.wrong})` } : undefined}>What was wrong</h4>
          <ul>{wrong.map((w) => <li key={w}>{w}</li>)}</ul>
        </section>
        <section data-focus="changed" style={glow(lit.changed)}>
          <h4 style={lit.changed ? { color: `rgba(253,186,116,${0.5 + 0.5 * lit.changed})` } : undefined}>What I changed</h4>
          <ul>{changed.map((c) => <li key={c}>{c}</li>)}</ul>
        </section>
      </div>
      <div data-focus="checks" style={lit.checks ? { boxShadow: `inset 0 0 0 ${2 * lit.checks}px rgba(52,211,153,${0.8 * lit.checks}), 0 0 ${40 * lit.checks}px rgba(52,211,153,${0.35 * lit.checks})` } : undefined}>
        <ChecksPanel stages={stages} />
      </div>
      <div className="result-tabs" role="tablist">
        {changes.map((c, i) => (
          <button key={c.name} type="button" role="tab" aria-selected={i === open} className={`chat-file-tab ${i === open ? 'is-active' : ''}`}>
            {c.name}
            <span className="diff-count"><span className="diff-count-add">+{c.added}</span> <span className="diff-count-del">−{c.removed}</span></span>
          </button>
        ))}
      </div>
      <div className="fix-file" data-focus="diff" style={lit.diff ? { boxShadow: `inset 0 0 0 ${2 * lit.diff}px rgba(249,115,22,${0.8 * lit.diff}), 0 0 ${40 * lit.diff}px rgba(249,115,22,${0.3 * lit.diff})` } : undefined}>
        <div className="chat-code-head">
          <span className="mono text-xs text-subtle truncate">{openChange.name} · changes</span>
          <div className="mini-seg" role="group">
            <button type="button" aria-pressed>Changes</button>
            <button type="button" aria-pressed={false}>Whole file</button>
          </div>
        </div>
        <DiffView diff={diff} />
      </div>
    </div>
  );
}

/** pages/Dashboard's credit card. */
export function CreditCard({ credits, lit = 0 }: { credits: number; lit?: number }) {
  return (
    <div className="card flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <div className="field-label">Credit balance</div>
        <div className="font-display text-4xl font-bold tabular-nums text-ink">
          {credits} <span className="text-lg font-medium text-subtle">{credits === 1 ? 'credit' : 'credits'}</span>
        </div>
        <p className="mt-2 text-sm text-subtle">
          <span style={lit ? { color: `rgba(253,186,116,${0.55 + 0.45 * lit})`, textShadow: `0 0 ${14 * lit}px rgba(249,115,22,0.8)` } : undefined}>
            Pack credits never expire.
          </span>{' '}Failed generations are never charged.
        </p>
      </div>
      <button type="button" className="btn-outline self-start sm:self-center">Buy credits</button>
    </div>
  );
}

/** MessageList's error row (a failed turn). */
export function ErrorRow({ children }: { children: ReactNode }) {
  return (
    <AssistantRow>
      <div className="notice notice-error min-w-0 flex-1" role="alert"><Icon name="warning" /> <span>{children}</span></div>
    </AssistantRow>
  );
}

/** The home page's code frame (components/home/Checks): a bar, then numbered lines. */
export function CodeFrame({ bar, children }: { bar: ReactNode; children: ReactNode }) {
  return (
    <figure className="frame" style={{ margin: 0 }}>
      <div className="frame-bar">{bar}</div>
      <pre className="catch-code">{children}</pre>
    </figure>
  );
}
