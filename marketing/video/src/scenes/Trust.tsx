// 7. Checked: the home page's replay frame (components/home/BuildReplay.tsx)
// for the replayed build (lib/demos/coffeeShop.ts): its files written and its
// real stages going from waiting to checking to passed, then the chat's
// result head with its Download button. Then a failed turn as the chat shows
// it, with the server's own message (backend/main.py: "AI generation failed.
// No credit was charged."), and the Account page's credit card, whose line
// says the rest (pages/Dashboard.tsx).
import type { CSSProperties } from 'react';
import { interpolate } from 'remotion';
import { COFFEE_SHOP } from '../../../../frontend-react/src/lib/demos/coffeeShop';
import { fwClass } from '../../../../frontend-react/src/lib/format';
import { clamp, ramp, shake } from '../lib/anim';
import type { Step } from '../lib/choreo';
import type { Beats } from '../lib/beats';
import type { Layout } from '../lib/layout';
import { Flash, Sparks } from '../components/Fx';
import { CreditCard, ErrorRow, Icon, ReplayStages, ResultHead, type Fw } from '../components/ui';
import { Place, type SceneProps } from './common';

const FAILED = 'AI generation failed.';
const NOT_CHARGED = 'No credit was charged.';
const LINES = COFFEE_SHOP.files.reduce((n, f) => n + f.content.split('\n').length, 0);
const STAGES = COFFEE_SHOP.checks.stages;

export function trustLayout(L: Layout) {
  return L.portrait
    ? {
      frame: { x: 60, y: 300, w: 960, scale: 2.4 }, head: { x: 60, y: 975, w: 760, scale: 1.85 },
      error: { x: 60, y: 430, w: 960, scale: 2.3 }, credit: { x: 60, y: 640, w: 960, scale: 2.3 },
      stage0: { x: 202, y: 648 }, stageGap: 60, download: { x: 200, y: 1090 },
      payEnd: { x: 980, y: 480 }, neverEnd: { x: 560, y: 895 },
      home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    }
    : {
      frame: { x: 640, y: 100, w: 1082, scale: 1.62 }, head: { x: 640, y: 575, w: 1082, scale: 1.5 },
      error: { x: 640, y: 260, w: 1082, scale: 1.7 }, credit: { x: 640, y: 450, w: 1082, scale: 1.7 },
      stage0: { x: 720, y: 330 }, stageGap: 49, download: { x: 1620, y: 700 },
      payEnd: { x: 1640, y: 240 }, neverEnd: { x: 1100, y: 560 },
      home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    };
}

type View = 'waiting' | 'running' | 'passed';

export function Trust({ frame, B, L, ch }: SceneProps) {
  const t = B.trust;
  const G = trustLayout(L);
  const P = L.portrait;

  // Each stage: waiting, then checking on its beat, passed six frames later.
  const views: { id: string; view: View }[] = STAGES.map((s, i) => ({
    id: s.id,
    view: frame >= t.stages[i] + 6 ? 'passed' : frame >= t.stages[i] ? 'running' : 'waiting',
  }));
  const passed = views.filter((v) => v.view === 'passed').length;
  const allPassed = passed === STAGES.length;
  const progress = interpolate(frame, [t.stages[0], t.stages[STAGES.length - 1] + 6], [0.72, 1], clamp);
  const glow = interpolate(frame, [t.download - 4, t.download + 2, t.download + 24], [0, 1, 0.5], clamp);
  const q = shake(frame, t.failed, 14, 12);
  const payK = interpolate(frame, [t.pay - 2, t.pay + 4, t.pay + 26], [0, 1, 0.6], clamp);
  const neverK = interpolate(frame, [t.never - 2, t.never + 5, t.never + 30], [0, 1, 0.7], clamp);
  // A stage word flashes as it turns green.
  const flash = (i: number) => interpolate(frame, [t.stages[i] + 6, t.stages[i] + 8, t.stages[i] + 18], [0, 1, 0], clamp);
  const statusOut = ramp(frame, t.stages[STAGES.length - 1] + 6, t.stages[STAGES.length - 1] + 12);

  return (
    <>
      {/* The home page's replay of the build: its files written, its checks running. */}
      <Place frame={frame} at={ch.from + 17} out={t.failed - 8} x={G.frame.x} y={G.frame.y} w={G.frame.w} scale={G.frame.scale}>
        <div className="frame frame-lit" data-phase={allPassed ? 'done' : 'checking'}>
          <div className="frame-bar">
            <span className="truncate"><b>ScriptForge</b> / {COFFEE_SHOP.folder}</span>
            <span className={`fw-badge ${fwClass(COFFEE_SHOP.framework)}`}>{COFFEE_SHOP.framework}</span>
          </div>
          <div className="replay-progress" style={{ ['--p' as string]: progress } as CSSProperties} aria-hidden="true" />
          <div className="replay-body" style={{ display: 'block', height: 'auto' }}>
            <div className="replay-thread" style={{ minHeight: 0, borderRight: 0 }}>
              <div className="chat-status !mb-0" style={{ opacity: 1 - statusOut }}><span className="chat-dot" /> Checking your script…</div>
              <ul className="replay-files">
                <li data-state="done">
                  <Icon name="check" />
                  <span className="truncate">{COFFEE_SHOP.files.length} files written</span>
                  <small>{LINES} lines</small>
                </li>
              </ul>
              <div style={{ position: 'relative' }}>
                <ReplayStages stages={views} />
                {/* The flash on each stage word as it passes. */}
                {views.map((v, i) => flash(i) > 0 && (
                  <div key={v.id} style={{
                    position: 'absolute', left: 0, top: i * 25, width: 82, height: 18, borderRadius: 99,
                    boxShadow: `0 0 ${18 * flash(i)}px rgba(52,211,153,${0.9 * flash(i)})`,
                  }} />
                ))}
              </div>
            </div>
          </div>
        </div>
      </Place>
      {t.stages.map((f, i) => (
        <Sparks key={i} frame={frame} at={f + 6} x={G.stage0.x} y={G.stage0.y + i * G.stageGap} count={9} power={0.35} seed={90 + i} />
      ))}

      {/* The chat's result: what you download once the checks are through. */}
      <Place frame={frame} at={t.download - 4} out={t.failed - 8} x={G.head.x} y={G.head.y} w={G.head.w} scale={G.head.scale}>
        <div className="result">
          <ResultHead title={COFFEE_SHOP.title} framework={COFFEE_SHOP.framework as Fw} files={COFFEE_SHOP.files.length}
            folder={COFFEE_SHOP.folder} glow={glow} />
        </div>
      </Place>
      <Sparks frame={frame} at={t.download + 1} x={G.download.x} y={G.download.y} count={14} power={0.5} seed={94} />

      {/* A failed build: never charged. */}
      <Place frame={frame} at={t.failed} x={G.error.x + q.x} y={G.error.y + q.y} w={G.error.w} scale={G.error.scale} from="left">
        <ErrorRow>
          {FAILED}{' '}
          <span style={payK > 0 ? {
            color: `rgba(254,243,199,${0.7 + 0.3 * payK})`, background: `rgba(249,115,22,${0.25 * payK})`, borderRadius: 6,
            padding: '0 4px', boxShadow: `0 0 ${18 * payK}px rgba(249,115,22,${0.6 * payK})`,
          } : undefined}>{NOT_CHARGED}</span>
        </ErrorRow>
      </Place>
      <Flash frame={frame} at={t.failed} color="#ef4444" strength={0.14} frames={8} />
      <Sparks frame={frame} at={t.pay} x={G.payEnd.x} y={G.payEnd.y} count={18} power={0.6} seed={95} />

      {/* Account: the balance, and the line about pack credits. */}
      <Place frame={frame} at={t.account} x={G.credit.x} y={G.credit.y} w={G.credit.w} scale={G.credit.scale} from="below">
        <CreditCard credits={1} lit={neverK} />
      </Place>
      <Sparks frame={frame} at={t.never} x={G.neverEnd.x} y={G.neverEnd.y} count={16} power={0.6} seed={96} />
    </>
  );
}

export function trustSteps(B: Beats, L: Layout): { start: { x: number; y: number; scale: number; facing: 1 | -1 }; steps: Step[] } {
  const t = B.trust;
  const G = trustLayout(L);
  const P = L.portrait;
  const steps: Step[] = [
    { kind: 'look', f0: 0, f1: t.end, look: P ? -0.55 : 0.8 },
    ...t.stages.map((f) => ({ kind: 'hop' as const, at: f + 6, height: 18 })),
    { kind: 'mood', f0: t.stages[4] + 6, f1: t.failed - 2, expression: 'happy' },
    { kind: 'point', f0: t.download - 6, f1: t.download + 18, angle: P ? -95 : -100 },
    { kind: 'mood', f0: t.failed, f1: t.pay - 2, expression: 'surprised' },
    { kind: 'shrug', f0: t.failed + 2, f1: t.pay - 6 },
    { kind: 'mood', f0: t.pay, f1: t.end, expression: 'happy' },
    { kind: 'hop', at: t.pay, height: 50 },
    { kind: 'point', f0: t.never - 4, f1: t.end - 6, angle: P ? -140 : -110 },
  ];
  return { start: { ...G.home, scale: G.scale, facing: P ? -1 : 1 }, steps };
}
