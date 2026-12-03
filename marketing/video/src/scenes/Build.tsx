// 3. Describe it: the description typed into the chat's composer, a free plan
// first, then every file of the resource written — the real Standard build
// the home page replays (frontend-react/src/lib/demos/coffeeShop.ts) — and
// the four frameworks of the composer's picker.
import { Easing, interpolate } from 'remotion';
import { COFFEE_SHOP } from '../../../../frontend-react/src/lib/demos/coffeeShop';
import { clamp, pop, ramp, typed } from '../lib/anim';
import type { Step } from '../lib/choreo';
import type { Beats } from '../lib/beats';
import type { Layout } from '../lib/layout';
import { standToHit } from '../components/Mascot';
import { Sparks } from '../components/Fx';
import { Composer, FRAMEWORKS, FwChips, FwMark, PlanCard, StreamingRow, UserBubble } from '../components/ui';
import { Place, type SceneProps } from './common';

/** A plan for this build in the planner's format (the build itself ran with
 * Plan off, so this one is written for the video; see README.md). */
export const PLAN = `Framework: ESX
A coffee counter players walk up to and buy a coffee from.

- An ox_target zone on the counter opens a small menu: Fresh Coffee, $5, paid in cash.
- Buy: the server checks the player is at the counter and has $5 cash, takes it and gives one 'coffee' item. Not enough cash: the menu shows an error and nothing changes.
- Each purchase is logged in a coffee_purchases table.

Config options: counter location, price, item name
Files: fxmanifest.lua, config.lua, client.lua, server.lua, sql/install.sql, html/index.html, html/style.css, html/script.js
Dependencies: es_extended, ox_target, oxmysql`;

const FILES = COFFEE_SHOP.files;

/** Where the scene's pieces sit, and the two buttons the mascot strikes. */
export function buildLayout(L: Layout) {
  if (L.portrait) {
    return {
      col: { x: 60, w: 960 },
      composerA: 360, bubble: 290, plan: 455, stream: 270, streamScale: 2.15, tailMax: 100,
      logo: { cx: 540, cy: 520, size: 260 }, chips: { y: 800, scale: 2.25 },
      sendBtn: { x: 905, y: 667 }, generateBtn: { x: 262, y: 886 }, planSwitch: { x: 127, y: 477 },
      home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    };
  }
  return {
    col: { x: 640, w: 1082 },
    composerA: 340, bubble: 100, plan: 230, stream: 215, streamScale: 1.95, tailMax: 100,
    logo: { cx: 1180, cy: 300, size: 220 }, chips: { y: 560, scale: 2.1 },
    sendBtn: { x: 1620, y: 618 }, generateBtn: { x: 808, y: 696 }, planSwitch: { x: 700, y: 400 },
    home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
  };
}

export function Build({ frame, B, L, ch }: SceneProps) {
  const b = B.build;
  const G = buildLayout(L);
  const fps = L.fps;
  const ui = L.ui;

  const chars = typed(frame, b.typeStart, COFFEE_SHOP.description.length, (COFFEE_SHOP.description.length / (b.typeEnd - b.typeStart)) * fps, fps);
  const sent = frame >= b.send + 2;
  const planOn = frame >= b.planOn;
  // The knob slides over the site's 0.18 s, eased.
  const planK = interpolate(frame, [b.planOn, b.planOn + 5], [0, 1], { ...clamp, easing: Easing.bezier(0.25, 0.1, 0.25, 1) });
  const pressing = frame >= b.send - 1 && frame <= b.send + 3;

  // Phase C: the frameworks.
  const phaseC = frame >= b.chips;
  const lit = b.fw.reduce((n, f, i) => (frame >= f - 1 ? i : n), -1);

  // The file being written and how far.
  const fileAt = b.files.map((f) => f.at);
  const listed = fileAt.filter((f) => frame >= f).length;
  const writing = listed - 1;
  const doneAt = (i: number) => (i + 1 < fileAt.length ? fileAt[i + 1] : b.written);
  const tail = (() => {
    if (writing < 0) return '';
    const lines = FILES[writing].content.split('\n');
    const u = interpolate(frame, [fileAt[writing], doneAt(writing)], [0.15, 1], clamp);
    const upTo = Math.max(1, Math.floor(lines.length * u));
    return lines.slice(Math.max(0, upTo - 5), upTo).join('\n');
  })();
  const written = frame >= b.written;

  return (
    <>
      {/* Phase A: the composer, typing, the Plan switch, send. */}
      <Place frame={frame} at={b.composer} out={b.send + 4} x={G.col.x} y={G.composerA} w={G.col.w} scale={ui}>
        <Composer
          mode="build" framework="ESX" probe="build.send"
          text={sent ? '' : COFFEE_SHOP.description.slice(0, chars)}
          placeholder="Describe your script — English or Bulgarian"
          caret={frame >= b.typeStart && !sent ? frame : null}
          showPlan planOn={planOn} planK={planK}
          sendLabel={planOn ? 'Plan · free' : 'Generate'}
          sendPressed={pressing}
          sendGlow={frame >= b.typeEnd && frame < b.send + 2}
        />
      </Place>

      {/* Phase A2/B: the thread. */}
      <Place frame={frame} at={b.send + 3} out={L.portrait ? b.stream - 4 : b.chips - 4} x={G.col.x} y={G.bubble} w={G.col.w} scale={ui} from="zoom" origin="right top">
        <UserBubble>{COFFEE_SHOP.description}</UserBubble>
      </Place>
      {frame < b.planCard && frame >= b.send + 6 && (
        <Place frame={frame} at={b.send + 6} out={b.planCard - 2} x={G.col.x} y={G.plan} w={G.col.w} scale={ui} from="left">
          <StreamingRow label="Writing a plan…" files={[]} />
        </Place>
      )}
      <Place frame={frame} at={b.planCard} out={b.generate + 3} x={G.col.x} y={G.plan} w={G.col.w} scale={ui} from="left">
        <PlanCard body={PLAN} probe="build.generate" pressed={frame >= b.generate - 1 && frame <= b.generate + 3}
          freeGlow={interpolate(frame, [b.free - 2, b.free + 4, b.free + 30], [0, 1, 0.4], clamp)}
          maxHeight={L.portrait ? 150 : 200} />
      </Place>
      <Place frame={frame} at={b.stream} out={b.chips - 4} x={G.col.x} y={G.stream} w={G.col.w} scale={G.streamScale} from="below">
        <StreamingRow
          label={written ? 'Checking your script…' : 'Generating your script…'}
          files={FILES.slice(0, Math.max(0, listed)).map((f, i) => ({ name: f.name, done: written || frame >= doneAt(i) }))}
          tail={tail ? <pre className="chat-live-tail" style={{ maxHeight: G.tailMax }}>{tail}</pre> : undefined}
        />
      </Place>
      {b.files.map((f, i) => {
        // A spark where each file lands in the list.
        const y = G.stream + (32 + 10 + i * 25 + 10) * G.streamScale;
        return <Sparks key={f.name} frame={frame} at={f.at} x={G.col.x + (42 + 6) * G.streamScale} y={y} count={12} power={0.45} seed={i + 3} />;
      })}

      {/* Phase C: QBCore, ESX, Qbox or standalone. */}
      {phaseC && (
        <>
          {FRAMEWORKS.map((fw, i) => {
            const k = pop(frame, b.fw[i], fps, { damping: 10, stiffness: 240 });
            const out = i < 3 ? ramp(frame, b.fw[i + 1] - 2, b.fw[i + 1] + 4) : 0;
            if (frame < b.fw[i] - 1 || out >= 1) return null;
            return (
              <div key={fw} style={{
                position: 'absolute', left: G.logo.cx, top: G.logo.cy,
                transform: `translate(-50%, -50%) scale(${(0.5 + 0.5 * k) * (1 - 0.3 * out)}) rotate(${(1 - k) * -12}deg)`,
                opacity: Math.min(1, k * 1.6) * (1 - out),
                filter: 'drop-shadow(0 20px 50px rgba(0,0,0,0.7))',
              }}>
                <FwMark fw={fw} size={G.logo.size} />
              </div>
            );
          })}
          <Sparks frame={frame} at={b.fw[0]} x={G.logo.cx} y={G.logo.cy} count={22} power={0.9} seed={51} />
          <Sparks frame={frame} at={b.fw[1]} x={G.logo.cx} y={G.logo.cy} count={22} power={0.9} seed={52} />
          <Sparks frame={frame} at={b.fw[2]} x={G.logo.cx} y={G.logo.cy} count={22} power={0.9} seed={53} />
          <Sparks frame={frame} at={b.fw[3]} x={G.logo.cx} y={G.logo.cy} count={22} power={0.9} seed={54} />
          <Place frame={frame} at={b.chips} x={L.portrait ? 75 : 700} y={G.chips.y} w={L.portrait ? 930 : 1000} scale={G.chips.scale} from="zoom">
            <div className="flex flex-col items-center gap-2">
              <span className="composer-label">Framework</span>
              <FwChips value={lit >= 0 ? FRAMEWORKS[lit] : null} glow={lit >= 0 ? FRAMEWORKS[lit] : null} />
            </div>
          </Place>
        </>
      )}

      {/* The blows land with sparks. */}
      <Sparks frame={frame} at={b.send} x={G.sendBtn.x} y={G.sendBtn.y} count={26} power={0.9} seed={11} />
      <Sparks frame={frame} at={b.generate} x={G.generateBtn.x} y={G.generateBtn.y} count={26} power={0.9} seed={12} />
    </>
  );
}

export function buildSteps(B: Beats, L: Layout): { start: { x: number; y: number; scale: number; facing: 1 | -1 }; steps: Step[] } {
  const b = B.build;
  const G = buildLayout(L);
  const P = L.portrait;
  const s = G.scale;
  const deep = s * 0.62; // on the UI, further into the picture
  const send = standToHit(G.sendBtn.x, G.sendBtn.y, deep, 1);
  const gen = standToHit(G.generateBtn.x, G.generateBtn.y, deep, 1);
  const steps: Step[] = [
    { kind: 'look', f0: 0, f1: b.planOn, look: P ? -0.7 : 0.8 },
    { kind: 'point', f0: b.planOn - 6, f1: b.planOn + 10, angle: P ? -150 : -128 },
    // Up to the send button, down again.
    { kind: 'jump', f0: b.send - 15, f1: b.send - 1, x: send.x, y: send.y, height: P ? 70 : 160, scale: deep },
    { kind: 'face', at: b.send - 1, facing: 1 },
    { kind: 'hit', at: b.send },
    { kind: 'jump', f0: b.send + 7, f1: b.send + 20, x: P ? 560 : G.home.x, y: G.home.y, height: 60, scale: s },
    { kind: 'mood', f0: b.free - 2, f1: b.free + 20, expression: 'happy' },
    // Up to Generate on the plan card.
    { kind: 'jump', f0: b.generate - 15, f1: b.generate - 1, x: gen.x, y: gen.y, height: P ? 90 : 150, scale: deep },
    { kind: 'face', at: b.generate - 1, facing: 1 },
    { kind: 'hit', at: b.generate },
    { kind: 'jump', f0: b.generate + 7, f1: b.generate + 21, x: G.home.x, y: G.home.y, height: 70, scale: s },
    { kind: 'face', at: b.generate + 22, facing: P ? -1 : 1 },
    { kind: 'look', f0: b.generate + 22, f1: b.chips, look: P ? -0.6 : 0.7 },
    ...b.files.filter((_, i) => i < 6).map((f) => ({ kind: 'hop' as const, at: f.at, height: 22 })),
    ...b.fw.map((f) => ({ kind: 'hop' as const, at: f - 2, height: 34 })),
    { kind: 'mood', f0: b.fw[0] - 2, f1: b.end, expression: 'happy' },
  ];
  return { start: { ...G.home, scale: s, facing: P ? -1 : 1 }, steps };
}
