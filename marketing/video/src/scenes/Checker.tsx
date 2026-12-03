// 8. Free Script Checker: a zip from somewhere else, struck into the checker,
// and the page's result for it — the real backend/script_checker.check() on an
// inert sample (data/checker-sample/car_dealer, see scripts/sample_data.py),
// laid out with the page's own helpers (frontend-react/src/lib/scriptChecker.ts).
// The camera follows the findings down, each with its file and line.
import { interpolate } from 'remotion';
import sample from '../data/checker-sample.json';
import type { CheckResult } from '../../../../frontend-react/src/lib/scriptChecker';
import { clamp, pop, ramp } from '../lib/anim';
import type { Step } from '../lib/choreo';
import type { Beats } from '../lib/beats';
import type { Layout } from '../lib/layout';
import { CameraLayer, cameraAt, useFocusRects, type Framing } from '../lib/focus';
import { standToHit } from '../components/Mascot';
import { Sparks } from '../components/Fx';
import { CheckerResult, Icon, UI } from '../components/ui';
import type { SceneProps } from './common';

const RESULT: CheckResult = { ...(sample as Omit<CheckResult, 'notes'>), notes: [] } as CheckResult;

export function checkerLayout(L: Layout) {
  return L.portrait
    ? {
      zip: { cx: 470, cy: 600, w: 520 }, zipHit: { x: 250, y: 610 }, head: { x: 60, y: 285, scale: 1.72 },
      result: { x: 60, y: 478, w: 960, scale: 2.0 }, clip: { top: 452, bottom: 1010 },
      home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    }
    : {
      zip: { cx: 1180, cy: 470, w: 480 }, zipHit: { x: 980, y: 480 }, head: { x: 640, y: 92, scale: 1.32 },
      result: { x: 640, y: 262, w: 1100, scale: 1.2 }, clip: { top: 236, bottom: 925 },
      home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    };
}

function checkerFraming(k: Beats['checker'], L: Layout): Framing[] {
  const P = L.portrait;
  // In 9:16 the result is drawn big and the camera only moves down it (a
  // zoom would push the rows' ends off the screen); in 16:9 it moves in.
  const a = { x: P ? 540 : 1190, y: P ? 731 : 600 };
  const z = P ? 1 : 1.18;
  return [
    { at: k.result, focus: null, zoom: 1 },
    { at: k.findings[0] - 3, focus: 'row0', zoom: z, anchor: a },
    { at: k.findings[1] + 1, focus: 'row1', zoom: z, anchor: a },
    { at: k.findings[2] + 5, focus: 'row2', zoom: z, anchor: a },
  ];
}

export function Checker({ frame, B, L }: SceneProps) {
  const k = B.checker;
  const G = checkerLayout(L);
  const fps = L.fps;
  const P = L.portrait;

  // The zip: tossed in from the right, spinning; struck up into the checker.
  const zipIn = pop(frame, k.zip, fps, { damping: 10, stiffness: 120 });
  const struck = ramp(frame, k.hit, k.hit + 10);
  const zipX = G.zip.cx + (1 - zipIn) * 760;
  const zipY = G.zip.cy - struck * (P ? 330 : 300);
  const zipRot = (1 - zipIn) * 120 - struck * 30;

  const headK = pop(frame, k.page, fps, { damping: 13, stiffness: 180 });
  const freeK = interpolate(frame, [k.free - 2, k.free + 4, k.free + 26], [0, 1, 0.5], clamp);
  const resultK = pop(frame, k.result, fps, { damping: 14, stiffness: 170 });
  const rowK = (i: number) => (frame < k.findings[i] - 1 ? 0 : pop(frame, k.findings[i], fps, { damping: 12, stiffness: 220 }));
  const lit = (i: number) => interpolate(frame, [k.findings[i], k.findings[i] + 4, k.findings[i] + 26], [0, 1, 0.35], clamp);
  const shown = k.findings.filter((f) => frame >= f - 1).length;
  const [ref, rects] = useFocusRects();
  const cam = cameraAt(frame, checkerFraming(k, L), rects, { x: G.result.x, y: G.result.y }, G.result.scale, 12);

  return (
    <>
      {frame >= k.zip - 1 && struck < 1 && (
        <div style={{
          position: 'absolute', left: zipX - G.zip.w / 2, top: zipY - 60, width: G.zip.w,
          transform: `rotate(${zipRot}deg) scale(${1 - 0.7 * struck})`, opacity: 1 - struck,
        }}>
          <div className="card" data-probe="checker.zip" style={{ display: 'flex', alignItems: 'center', gap: 22, padding: '24px 28px', fontSize: P ? 40 : 36, borderRadius: 22, borderStyle: 'dashed' }}>
            <span style={{ fontSize: P ? 60 : 54, color: '#a1a1aa', display: 'flex' }}><Icon name="archive" /></span>
            <span style={{ fontFamily: '"JetBrains Mono", monospace', fontWeight: 700, color: '#f0f0f5' }}>{sample.resource}.zip</span>
          </div>
        </div>
      )}
      <Sparks frame={frame} at={k.hit} x={G.zipHit.x} y={G.zipHit.y} count={26} power={1} seed={101} />

      {/* The page's header. */}
      {frame >= k.page - 1 && (
        <div style={{
          position: 'absolute', left: G.head.x, top: G.head.y,
          transform: `translateY(${(1 - headK) * -60}px)`, opacity: Math.min(1, headK * 1.6),
        }}>
          <UI width={(P ? 960 : 1100) / G.head.scale} scale={G.head.scale}>
            <div className="eyebrow mb-2" style={freeK ? { textShadow: `0 0 ${16 * freeK}px rgba(249,115,22,0.9)` } : undefined}>Free tool</div>
            <h1 className="h-page" style={{ fontSize: P ? 34 : 40, lineHeight: 1.05 }}>
              <span style={freeK ? { color: `rgba(253,186,116,${0.6 + 0.4 * freeK})`, textShadow: `0 0 ${20 * freeK}px rgba(249,115,22,0.8)` } : undefined}>Free</span> FiveM Script Checker
            </h1>
          </UI>
        </div>
      )}

      {/* The result, its findings by file and line. */}
      <CameraLayer cam={cam} clip={G.clip}>
        {frame >= k.result - 1 && (
          <div style={{
            position: 'absolute', left: G.result.x, top: G.result.y, width: G.result.w,
            transform: `translateY(${(1 - resultK) * 120}px) scale(${0.94 + 0.06 * resultK})`, transformOrigin: 'center top',
            opacity: Math.min(1, resultK * 1.6),
          }}>
            <UI width={G.result.w / G.result.scale} scale={G.result.scale}>
              <div ref={ref} style={{ position: 'relative' }}>
                <CheckerResult result={RESULT} shown={shown} rowK={rowK} lit={lit} />
              </div>
            </UI>
          </div>
        )}
      </CameraLayer>
    </>
  );
}

export function checkerSteps(B: Beats, L: Layout): { start: { x: number; y: number; scale: number; facing: 1 | -1 }; steps: Step[] } {
  const k = B.checker;
  const G = checkerLayout(L);
  const P = L.portrait;
  const deep = G.scale * 0.8;
  // The blow lands on the zip's left end, from its left.
  const zipHit = standToHit(G.zipHit.x, G.zipHit.y, deep, 1);
  const steps: Step[] = [
    { kind: 'look', f0: 0, f1: k.hit, look: P ? -0.4 : 0.9 },
    { kind: 'mood', f0: k.zip + 4, f1: k.hit - 12, expression: 'worried' },
    { kind: 'jump', f0: k.hit - 15, f1: k.hit - 1, x: zipHit.x, y: zipHit.y, height: P ? 90 : 120, scale: deep },
    { kind: 'face', at: k.hit - 1, facing: 1 },
    { kind: 'hit', at: k.hit },
    { kind: 'jump', f0: k.hit + 8, f1: k.hit + 22, x: G.home.x, y: G.home.y, height: 70, scale: G.scale },
    { kind: 'face', at: k.hit + 23, facing: P ? -1 : 1 },
    { kind: 'mood', f0: k.free - 2, f1: k.free + 14, expression: 'happy' },
    { kind: 'hop', at: k.free, height: 40 },
    { kind: 'look', f0: k.hit + 23, f1: k.end, look: P ? -0.6 : 0.8 },
    { kind: 'point', f0: k.findings[0] - 4, f1: k.end - 8, angle: P ? -135 : -110 },
    { kind: 'mood', f0: k.findings[0], f1: k.end, expression: 'determined' },
  ];
  return { start: { ...G.home, scale: G.scale, facing: P ? -1 : 1 }, steps };
}
