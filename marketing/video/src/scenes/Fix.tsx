// 5. Fix my script: the user's broken resource (a fixture with a real syntax
// error and a wrong qb-core export, backend/tests/fixtures/fix/qb-broken-shop),
// its zip and console error in the Fix composer, and the fix back as a
// FixCard: what was wrong, what changed, the diff and the checks. The data is
// produced by scripts/sample_data.py with RP Forge's own fix code.
import { interpolate } from 'remotion';
import fix from '../data/fix-sample.json';
import { clamp, pop, ramp, rand, shake } from '../lib/anim';
import type { Step } from '../lib/choreo';
import type { Beats } from '../lib/beats';
import type { Layout } from '../lib/layout';
import { standToHit } from '../components/Mascot';
import { Flash, Sparks } from '../components/Fx';
import { CodeLines, Composer, FixResult } from '../components/ui';
import { CameraLayer, cameraAt, useFocusRects, type Framing, type Rects } from '../lib/focus';
import { Place, Window, type SceneProps } from './common';

/** formatBytes of the code the page sends: Composer's "N code files sent (size)". */
const SENT = `${fix.files} code files sent (${Math.ceil(fix.code_bytes / 1000)} KB)`;
const KEPT = `${fix.unchanged} code file${fix.unchanged === 1 ? '' : 's'}`;
const FLAGGED = 16; // the line FXServer's compile error names

export function fixLayout(L: Layout) {
  return L.portrait
    ? {
      code: { x: 60, y: 330, w: 960 }, composer: { x: 60, y: 300, w: 960 }, card: { x: 60, y: 285, w: 960, scale: 1.95 },
      clip: { top: 280, bottom: 1262 },
      sendBtn: { x: 941, y: 885 }, home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    }
    : {
      code: { x: 640, y: 150, w: 1082 }, composer: { x: 640, y: 160, w: 1082 }, card: { x: 610, y: 92, w: 1210, scale: 1.3 },
      clip: { top: 70, bottom: 920 },
      sendBtn: { x: 1652, y: 659 }, home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    };
}

function fixFraming(x: Beats['fix'], L: Layout, rects: Rects | null): Framing[] {
  const P = L.portrait;
  const G = fixLayout(L);
  const keepX = G.card.x + G.card.w / 2;
  if (P) {
    // 9:16 has the card as the site lays it out on a phone, one column and
    // taller than the screen: the whole card first (the diff at its foot),
    // then in on each part the voice-over names, top to bottom, never wider
    // than the screen.
    const mid = (G.clip.top + G.clip.bottom) / 2;
    const all = rects?.all;
    const fit = all ? Math.min(1, (G.clip.bottom - G.clip.top - 70) / (all.h * G.card.scale)) : 0.6;
    const a = (dy = 0) => ({ x: 540, y: mid + dy });
    return [
      { at: x.card, focus: 'all', zoom: fit, anchor: a(), keepX },
      { at: x.wrong - 7, focus: 'wrong', zoom: 1, anchor: a(-90), keepX },
      { at: x.changed - 7, focus: 'changed', zoom: 1, anchor: a(-90), keepX },
      { at: x.green - 7, focus: 'checks', zoom: 1, anchor: a(-90), keepX },
    ];
  }
  // 16:9 has the room for the whole card: it only follows each part down and
  // keeps the card's sides on screen.
  const a = (y: number) => ({ x: 1175, y });
  return [
    { at: x.card, focus: null, zoom: 1 },
    { at: x.diff - 8, focus: 'diff', zoom: 1.12, anchor: a(560), keepX },
    { at: x.wrong - 7, focus: 'wrong', zoom: 1.15, anchor: a(470), keepX },
    { at: x.changed - 7, focus: 'changed', zoom: 1.15, anchor: a(470), keepX },
    { at: x.green - 7, focus: 'checks', zoom: 1.12, anchor: a(520), keepX },
  ];
}

/** A crack drawn across the editor when the script breaks. */
function Crack({ frame, at, w, h }: { frame: number; at: number; w: number; h: number }) {
  if (frame < at) return null;
  const k = ramp(frame, at, at + 5);
  const pts: [number, number][] = [];
  const n = 11;
  for (let i = 0; i <= n; i++) {
    const x = (i / n) * w;
    const y = h * 0.62 + (rand(i * 3.7 + 1) - 0.5) * h * 0.34 + (i % 2 ? -1 : 1) * h * 0.05;
    pts.push([x, y]);
  }
  const d = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join(' ');
  const branch = `M${pts[4][0]} ${pts[4][1]} l 30 46 l -12 40 M${pts[8][0]} ${pts[8][1]} l -26 -50 l 18 -34`;
  const len = w * 1.4;
  return (
    <svg width={w} height={h} style={{ position: 'absolute', left: 0, top: 0, overflow: 'visible', pointerEvents: 'none' }}>
      <path d={d} fill="none" stroke="rgba(239,68,68,0.55)" strokeWidth={14} strokeLinejoin="round"
        strokeDasharray={len} strokeDashoffset={len * (1 - k)} style={{ filter: 'blur(6px)' }} />
      <path d={d} fill="none" stroke="#fff5f5" strokeWidth={4} strokeLinejoin="round" strokeDasharray={len} strokeDashoffset={len * (1 - k)} />
      <path d={branch} fill="none" stroke="#fecaca" strokeWidth={3} opacity={k} />
    </svg>
  );
}

export function Fix({ frame, B, L, ch }: SceneProps) {
  const x = B.fix;
  const G = fixLayout(L);
  const fps = L.fps;
  const P = L.portrait;

  // A: the broken file, cracking on "broken".
  // In once the chapter title has started to park, so it never sits under it.
  const codeIn = pop(frame, ch.from + 11, fps, { damping: 12, stiffness: 190 });
  const intoZip = ramp(frame, x.upload - 2, x.upload + 9);
  const q = shake(frame, x.broken, 18, 14);
  const codeLines = fix.excerpt.lines;

  // B: the composer — the zip, then the pasted error.
  const pasted = frame >= x.paste;
  const pasteFlash = interpolate(frame, [x.paste, x.paste + 3, x.paste + 14], [0, 1, 0], clamp);

  // C: the fix, and what it shows.
  const litK = (f0: number) => interpolate(frame, [f0, f0 + 5, f0 + 22, f0 + 34], [0, 1, 1, 0.35], clamp);
  const green = interpolate(frame, [x.green, x.green + 4, x.green + 30], [0, 1, 0.6], clamp);
  // The camera moves in on what the voice-over names: the diff, what was wrong, what changed, the checks.
  const [ref, rects] = useFocusRects();
  const cam = cameraAt(frame, fixFraming(x, L, rects), rects, { x: G.card.x, y: G.card.y }, G.card.scale);
  const diffLit = interpolate(frame, [x.diff - 3, x.diff + 3, x.diff + 14, x.wrong - 4], [0, 1, 1, 0], clamp);

  return (
    <>
      {frame < x.upload + 10 && (
        <div style={{
          position: 'absolute', left: G.code.x + q.x, top: G.code.y + q.y, width: G.code.w,
          transform: `translateY(${(1 - codeIn) * 140 + intoZip * (P ? 230 : 210)}px) scale(${(0.9 + 0.1 * codeIn) * (1 - 0.82 * intoZip)})`,
          transformOrigin: 'center top', opacity: Math.min(1, codeIn * 1.5) * (1 - intoZip),
        }}>
          <Window title={<span>qb-broken-shop / <b style={{ color: '#e4e4e7' }}>{fix.excerpt.file}</b></span>} tone={frame >= x.broken ? 'bad' : 'neutral'}>
            <pre className="catch-code" style={{ fontSize: P ? 21 : 19, padding: '14px 0' }}>
              <CodeLines lines={codeLines} language="lua" from={fix.excerpt.from} marks={frame >= x.broken ? [FLAGGED] : []} markClass="is-flagged" />
            </pre>
            {frame >= x.broken && (
              <div style={{
                padding: '14px 20px', borderTop: '1px solid rgba(239,68,68,0.35)', background: 'rgba(239,68,68,0.1)',
                fontFamily: '"JetBrains Mono", monospace', fontSize: P ? 23 : 21, color: '#fca5a5',
                opacity: ramp(frame, x.broken + 2, x.broken + 8),
              }}>
                client.lua:{FLAGGED}: unexpected symbol near &apos;)&apos;
              </div>
            )}
          </Window>
          <Crack frame={frame} at={x.broken} w={G.code.w} h={P ? 420 : 380} />
        </div>
      )}
      <Flash frame={frame} at={x.broken} color="#ef4444" strength={0.22} frames={10} />
      <Sparks frame={frame} at={x.broken} x={G.code.x + G.code.w * 0.45} y={G.code.y + (P ? 250 : 230)} count={22} power={0.8} seed={71} />

      <Place frame={frame} at={x.upload - 6} out={x.send + 4} x={G.composer.x} y={G.composer.y} w={G.composer.w} scale={L.ui}>
        <div style={{ position: 'relative' }}>
          <Composer
            mode="fix" framework="QBCore" probe="fix.send"
            detected={`Detected ${fix.detected.framework} — ${fix.detected.reason}.`}
            fixZip={frame >= x.upload + 4 ? { label: fix.source, summary: SENT } : null}
            errorText={pasted ? fix.console : ''}
            text="" placeholder="What did you expect to happen? (optional)"
            sendLabel="Fix"
            sendPressed={frame >= x.send - 1 && frame <= x.send + 3}
            sendGlow={pasted && frame < x.send}
          />
          {pasteFlash > 0 && (
            <div style={{ position: 'absolute', inset: 0, borderRadius: 18, boxShadow: `inset 0 0 0 3px rgba(249,115,22,${pasteFlash}), 0 0 40px rgba(249,115,22,${0.5 * pasteFlash})` }} />
          )}
        </div>
      </Place>
      <Sparks frame={frame} at={x.send} x={G.sendBtn.x} y={G.sendBtn.y} count={26} power={0.9} seed={72} />

      <CameraLayer cam={cam} clip={G.clip}>
        <Place frame={frame} at={x.card} x={G.card.x} y={G.card.y} w={G.card.w} scale={G.card.scale} from="zoom">
          <div ref={ref} style={{ position: 'relative' }}>
            <div data-focus="all">
            <FixResult
              title={`Fix: ${fix.source.replace(/\.zip$/, '')}`} framework="QBCore" kept={KEPT}
              wrong={fix.summary.wrong} changed={fix.summary.changed}
              stages={fix.verification.stages} changes={fix.changes}
              open={frame >= x.diff - 8 ? 1 : 0}
              lit={{ wrong: litK(x.wrong), changed: litK(x.changed), checks: green, diff: P ? diffLit : 0 }}
              stacked={P}
            />
            </div>
          </div>
        </Place>
      </CameraLayer>
      <Sparks frame={frame} at={x.green} x={P ? 750 : G.card.x + G.card.w * 0.3} y={P ? 605 : G.card.y + 330} count={30} power={1} seed={73} />
    </>
  );
}

export function fixSteps(B: Beats, L: Layout): { start: { x: number; y: number; scale: number; facing: 1 | -1 }; steps: Step[] } {
  const x = B.fix;
  const G = fixLayout(L);
  const P = L.portrait;
  const deep = G.scale * 0.62;
  const send = standToHit(G.sendBtn.x, G.sendBtn.y, deep, 1);
  const steps: Step[] = [
    { kind: 'look', f0: 0, f1: x.upload, look: P ? -0.5 : 0.8 },
    { kind: 'mood', f0: x.broken, f1: x.upload - 4, expression: 'surprised' },
    { kind: 'hop', at: x.broken + 1, height: 55 },
    { kind: 'shrug', f0: x.broken + 14, f1: x.upload - 6 },
    { kind: 'point', f0: x.upload - 2, f1: x.paste - 8, angle: P ? -150 : -115 },
    { kind: 'tap', at: x.paste },
    { kind: 'mood', f0: x.paste, f1: x.send + 20, expression: 'determined' },
    { kind: 'jump', f0: x.send - 15, f1: x.send - 1, x: send.x, y: send.y, height: P ? 80 : 150, scale: deep },
    { kind: 'face', at: x.send - 1, facing: 1 },
    { kind: 'hit', at: x.send },
    { kind: 'jump', f0: x.send + 7, f1: x.send + 21, x: G.home.x, y: G.home.y, height: 70, scale: G.scale },
    { kind: 'face', at: x.send + 22, facing: P ? -1 : 1 },
    { kind: 'look', f0: x.send + 22, f1: x.end, look: P ? -0.6 : 0.8 },
    { kind: 'point', f0: x.wrong - 4, f1: x.changed + 12, angle: P ? -140 : -110 },
    { kind: 'mood', f0: x.green - 2, f1: x.end, expression: 'happy' },
    { kind: 'hop', at: x.green, height: 45 },
  ];
  return { start: { ...G.home, scale: G.scale, facing: P ? -1 : 1 }, steps };
}
