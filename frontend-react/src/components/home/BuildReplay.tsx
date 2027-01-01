import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router';
import Icon from '../Icon';
import { CodeLines } from './code';
import { COFFEE_SHOP as DEMO } from '../../lib/demos/coffeeShop';
import { fwClass } from '../../lib/format';
import { findingSummary, fixedLines, flaggedLines, frameAt, planReplay, type StageView } from '../../lib/homeReplay';
import { useT } from '../../lib/i18n';
import { streamStatus } from '../../lib/turn';

/** Rows of code kept on screen while a file is being written. */
const TAIL_LINES = 20;

const FILE_LINES = DEMO.files.map((f) => f.content.split('\n'));
/** The file the delivered result opens on. */
const SERVER = Math.max(0, DEMO.files.findIndex((f) => f.name === 'server.lua'));
const DRAFT_LANGUAGE = DEMO.files.find((f) => f.name === DEMO.firstDraft.file)?.language ?? 'plaintext';

const FLAGGED = flaggedLines(DEMO);
const FIXED = fixedLines(DEMO);

const STEPS: { title: string; body: string }[] = [
  { title: 'Describe', body: 'Plain words, in English or Bulgarian. Turn Plan on to see and edit a free plan first, or attach up to two screenshots of a UI you like.' },
  { title: 'Write', body: 'Every file of the resource is written while you watch: manifest, config, client, server, SQL and the NUI page.' },
  { title: 'Check', body: 'The draft is compiled and read for known FiveM mistakes. A draft that fails is sent back once with what was found.' },
  { title: 'Deliver', body: 'Download the zip with its README and check report, or send it to your server. A build that isn\'t delivered isn\'t charged.' },
];

const STAGE_WORD: Record<StageView, string> = {
  waiting: 'waiting', running: 'checking', flagged: '1 finding',
  passed: 'passed', failed: 'issues', warn: 'warnings', skipped: 'skipped',
};

/** The home page's replay of one real build (lib/demos/coffeeShop.ts): the
 * description typed and sent, the files written, the first draft's finding,
 * the corrected draft passing each check, the result. lib/homeReplay.ts says
 * what is on screen at each moment; this runs the clock and draws it.
 *
 * It renders the delivered result first — what the prerendered page, a
 * visitor without JavaScript and reduced motion get — and starts playing the
 * first time it scrolls into view. It pauses off screen, on the Pause button,
 * and when the visitor opens one of the result's files. */
export default function BuildReplay({ tier }: { tier?: { label: string; credits: number } | null }) {
  const t = useT();
  const plan = useMemo(() => planReplay(DEMO), []);
  const [time, setTime] = useState(plan.doneAt);
  const [playing, setPlaying] = useState(false);
  const [picked, setPicked] = useState<number | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const clock = useRef(plan.doneAt);
  // Paused by leaving the viewport (resumes on return), not by the visitor.
  const away = useRef(false);

  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let prev = performance.now();
    let shown = clock.current;
    const tick = (now: number) => {
      // A tab left in the background must not jump the replay ahead on return.
      const next = clock.current + Math.min(now - prev, 100);
      prev = now;
      clock.current = next >= plan.total ? 0 : next;
      if (clock.current < shown || clock.current - shown >= 40) {
        shown = clock.current;
        setTime(shown);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, plan]);

  useEffect(() => {
    const el = root.current;
    if (!el || typeof IntersectionObserver === 'undefined') return;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
    let started = false;
    const io = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting && !started) {
        started = true;
        restart();
      } else if (!entry.isIntersecting) {
        setPlaying((on) => { away.current = on; return false; });
      } else if (away.current) {
        away.current = false;
        setPlaying(true);
      }
    }, { threshold: 0.3 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  function restart() {
    clock.current = 0;
    away.current = false;
    setPicked(null);
    setTime(0);
    setPlaying(true);
  }

  function toggle() {
    away.current = false;
    if (playing) setPlaying(false);
    else if (clock.current >= plan.doneAt) restart();
    else setPlaying(true);
  }

  const frame = frameAt(DEMO, plan, time);
  const names = DEMO.files.slice(0, frame.filesListed).map((f) => f.name);
  const status = streamStatus({ kind: 'build', text: '', files: names, written: frame.phase === 'checking' });
  const done = frame.phase === 'done';
  const checked = frame.phase === 'checking' || done;

  // What the code pane shows: the file being written, the passage the finding
  // names (first draft, then corrected), or — on the result — any file.
  let pane: { label: string; lines: readonly string[]; language: string; from: number; marks?: number[]; markClass?: string; dedent?: boolean } | null = null;
  if (done) {
    const i = picked ?? SERVER;
    pane = { label: DEMO.files[i].name, lines: FILE_LINES[i], language: DEMO.files[i].language, from: 1 };
  } else if (frame.phase === 'checking') {
    pane = frame.retried
      ? { label: `${DEMO.firstDraft.file} · corrected`, lines: DEMO.firstDraft.after.lines, language: DRAFT_LANGUAGE, from: DEMO.firstDraft.after.from, marks: FIXED, markClass: 'is-fixed', dedent: true }
      : { label: `${DEMO.firstDraft.file} · first draft`, lines: DEMO.firstDraft.before.lines, language: DRAFT_LANGUAGE, from: DEMO.firstDraft.before.from, marks: frame.caught ? FLAGGED : [], markClass: 'is-flagged', dedent: true };
  } else if (frame.filesListed > 0) {
    const i = frame.writing?.index ?? frame.filesListed - 1;
    const upTo = frame.writing?.lines ?? FILE_LINES[i].length;
    const start = Math.max(0, upTo - TAIL_LINES);
    pane = { label: DEMO.files[i].name, lines: FILE_LINES[i].slice(start, upTo), language: DEMO.files[i].language, from: start + 1 };
  }

  return (
    <div>
      <div ref={root} className="frame" data-phase={frame.phase}>
        <div className="frame-bar">
          <span className="truncate"><b>ScriptForge</b> / {DEMO.folder}</span>
          <span className={`fw-badge ${fwClass(DEMO.framework)} hidden sm:inline-block`}>{DEMO.framework}</span>
          {tier && <span className="hidden whitespace-nowrap md:inline">{tier.label} · {tier.credits} {tier.credits === 1 ? 'credit' : 'credits'}</span>}
          <span className="ml-auto flex flex-shrink-0 items-center gap-1">
            <button type="button" className="chat-icon-btn" onClick={toggle} aria-pressed={!playing}>
              <Icon name={playing ? 'pause' : 'play'} /> {playing ? 'Pause' : 'Play'}
            </button>
            <button type="button" className="chat-icon-btn" onClick={restart}>
              <Icon name="replay" /> Replay
            </button>
          </span>
        </div>
        <div className="replay-progress" style={{ ['--p' as string]: frame.progress }} aria-hidden="true" />

        <div className="replay-body">
          <div className="replay-thread">
            {frame.sent && <div className="replay-user">{DEMO.description}</div>}

            {frame.sent && !done && (
              <div className="chat-status !mb-0"><span className="chat-dot" /> {status.label}</div>
            )}
            {done && (
              <div className="replay-result">
                <strong>{DEMO.title}</strong>
                <span className={`fw-badge ${fwClass(DEMO.framework)}`}>{DEMO.framework}</span>
                <span className="replay-meta">{DEMO.files.length} files + README · resources/{DEMO.folder}</span>
              </div>
            )}

            {frame.sent && !checked && (
              <ul className="replay-files">
                {DEMO.files.slice(0, frame.filesListed).map((f, i) => (
                  <li key={f.name} data-state={i < frame.filesDone ? 'done' : 'writing'}>
                    <Icon name={i < frame.filesDone ? 'check' : 'code'} />
                    <span className="truncate">{f.name}</span>
                    <small>{FILE_LINES[i].length} lines</small>
                  </li>
                ))}
              </ul>
            )}
            {checked && (
              <ul className="replay-files">
                <li data-state="done">
                  <Icon name="check" />
                  <span className="truncate">{DEMO.files.length} files written</span>
                  <small>{FILE_LINES.reduce((n, lines) => n + lines.length, 0)} lines</small>
                </li>
              </ul>
            )}

            {checked && (
              <ul className="replay-stages">
                {DEMO.checks.stages.map((stage, i) => (
                  <li key={stage.id} data-view={frame.stages[i]}>
                    <span className="stage-word">{STAGE_WORD[frame.stages[i]]}</span>
                    {t(`verify.stage.${stage.id}`)}
                  </li>
                ))}
              </ul>
            )}
            {frame.caught && (
              <p className="replay-caught">
                <b>Found in the first draft</b>
                {findingSummary(DEMO.firstDraft.finding)}
              </p>
            )}
            {frame.retried && (
              <p className="replay-note">
                <b>Corrected once</b>
                {t('verify.retried')}
              </p>
            )}

            <div className="replay-composer" aria-hidden="true">
              {frame.sent ? (
                <p data-empty="true">{t('chat.placeholder')}</p>
              ) : (
                <p>{DEMO.description.slice(0, frame.typed)}<span className="replay-caret" /></p>
              )}
              <span className="btn-primary btn-sm">
                <Icon name="sparkles" /> {done ? 'Update' : 'Generate'}{tier ? ` · ${tier.credits} ${tier.credits === 1 ? 'credit' : 'credits'}` : ''}
              </span>
            </div>
          </div>

          <div className="replay-code">
            <div className="replay-code-head" role={done ? 'tablist' : undefined} aria-label={done ? 'Files of the build' : undefined}>
              {done ? DEMO.files.map((f, i) => (
                <button
                  key={f.name}
                  type="button"
                  role="tab"
                  aria-selected={i === (picked ?? SERVER)}
                  className="replay-tab"
                  onClick={() => { setPicked(i); setPlaying(false); away.current = false; }}
                >
                  {f.name}
                </button>
              )) : (
                <span className="px-1.5">{pane ? pane.label : 'The files appear here as they are written'}</span>
              )}
            </div>
            <pre className="code-pane" tabIndex={done ? 0 : undefined}>
              {pane && (
                <CodeLines lines={pane.lines} language={pane.language} from={pane.from} marks={pane.marks} markClass={pane.markClass} dedent={pane.dedent} />
              )}
            </pre>
          </div>
        </div>
      </div>

      <ol className="steps mt-6">
        {STEPS.map((step, i) => (
          <li key={step.title} className="step" data-on={i <= frame.step}>
            <h3>{step.title}</h3>
            <p>{step.body}</p>
          </li>
        ))}
      </ol>

      <p className="mt-8 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-subtle">
        <span>
          A real {tier?.label ?? 'Standard'} build from our benchmark run of 3 October 2026, replayed: its description,
          its files, and what the checks found in its first draft.
        </span>
        <Link to="/scriptforge" className="link whitespace-nowrap">Try it with your own idea</Link>
      </p>
    </div>
  );
}
