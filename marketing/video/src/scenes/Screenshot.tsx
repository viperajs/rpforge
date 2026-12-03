// 4. Screenshot to script: a screenshot of a shop UI dropped onto the
// composer, sent, and the shop UI the build writes from it. The screenshot is
// drawn for the video (data/screenshot/shop.html, rendered by
// scripts/make-screenshot.mjs: no brand, no emoji artwork), and so is the
// built page — an illustration of what a build produces (README.md says so).
import { Img, interpolate, staticFile } from 'remotion';
import { clamp, pop, ramp, typed } from '../lib/anim';
import type { Step } from '../lib/choreo';
import type { Beats } from '../lib/beats';
import type { Layout } from '../lib/layout';
import { standToHit } from '../components/Mascot';
import { Sparks } from '../components/Fx';
import { Composer, Icon, StreamingRow } from '../components/ui';
import { shotCaption } from '../../../../frontend-react/src/lib/images';
import shot from '../data/screenshot.json';
import { Place, type SceneProps } from './common';

const SHOT = shot.file;
/** The composer's thumbnail caption for it (it fits the cap, so it is sent as it is). */
const SHOT_CAPTION = shotCaption({ width: shot.width, height: shot.height, bytes: shot.bytes });
const ASK = 'A shop menu like this one';

export function screenshotLayout(L: Layout) {
  return L.portrait
    ? {
      shot: { x: 70, y: 330, w: 940 }, composer: { x: 60, y: 560, w: 960 }, thread: 330, result: { x: 50, y: 300, w: 980 },
      sendBtn: { x: 900, y: 972 }, home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    }
    : {
      shot: { x: 700, y: 120, w: 1000 }, composer: { x: 640, y: 420, w: 1082 }, thread: 160, result: { x: 610, y: 95, w: 1180 },
      sendBtn: { x: 1625, y: 795 }, home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    };
}

/** The page a build writes from the screenshot: the same layout, its own name. */
function BuiltShop({ w }: { w: number }) {
  const u = w / 1000;
  const items = [['Sandwich', '$5', '#f59e0b'], ['Donut', '$3', '#ec4899'], ['Burrito', '$7', '#f97316'],
    ['Chocolate', '$2', '#a16207'], ['Salad', '$6', '#22c55e'], ['Apple', '$1', '#ef4444']];
  const cats = ['Food', 'Drinks', 'Tools', 'Electronics'];
  return (
    <div style={{
      width: w, height: 600 * u, display: 'flex', borderRadius: 22 * u, overflow: 'hidden', fontFamily: 'Inter, system-ui, sans-serif',
      background: '#f4f1ea', boxShadow: '0 40px 100px -30px rgba(0,0,0,0.9)',
    }}>
      <div style={{ width: 220 * u, background: '#1f7a4d', padding: 24 * u, display: 'flex', flexDirection: 'column', gap: 12 * u, color: 'white' }}>
        <div style={{ background: '#ffd23f', color: '#14532d', borderRadius: 10 * u, padding: `${10 * u}px ${8 * u}px`, fontWeight: 900, fontSize: 25 * u, textAlign: 'center', letterSpacing: 0.5 * u }}>General Store</div>
        {cats.map((c, i) => (
          <div key={c} style={{ padding: `${10 * u}px ${12 * u}px`, borderRadius: 10 * u, fontWeight: 700, fontSize: 21 * u, background: i === 0 ? 'rgba(255,255,255,0.18)' : undefined }}>{c}</div>
        ))}
      </div>
      <div style={{ flex: 1, padding: 24 * u }}>
        <div style={{ fontWeight: 800, fontSize: 30 * u, color: '#1d2b3a' }}>Food</div>
        <div style={{ color: '#6b7280', fontSize: 18 * u, marginBottom: 16 * u }}>Pick what you need, pay at the till.</div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 14 * u }}>
          {items.map(([name, price, tint]) => (
            <div key={name} style={{ background: 'white', borderRadius: 14 * u, padding: 12 * u, border: `${2 * u}px solid #e5e1d6` }}>
              <div style={{ height: 64 * u, borderRadius: 10 * u, background: '#ffe9a8', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <div style={{ width: 34 * u, height: 34 * u, borderRadius: 17 * u, background: tint, opacity: 0.85 }} />
              </div>
              <div style={{ fontWeight: 700, fontSize: 18 * u, color: '#1d2b3a', marginTop: 8 * u }}>{name}</div>
              <div style={{ fontWeight: 900, fontSize: 20 * u, color: '#1f7a4d' }}>{price}</div>
              <div style={{ marginTop: 8 * u, background: '#1f7a4d', color: 'white', borderRadius: 8 * u, textAlign: 'center', fontWeight: 700, fontSize: 15 * u, padding: `${7 * u}px 0` }}>Add to cart</div>
            </div>
          ))}
        </div>
      </div>
      <div style={{ width: 240 * u, background: '#fffdf7', borderLeft: `${2 * u}px solid #e5e1d6`, padding: 22 * u, display: 'flex', flexDirection: 'column', color: '#374151', fontSize: 18 * u }}>
        <div style={{ fontWeight: 800, fontSize: 24 * u, color: '#1d2b3a', marginBottom: 10 * u }}>Cart</div>
        {[['2× Sandwich', '$10'], ['1× Donut', '$3'], ['1× Apple', '$1']].map(([a, b]) => (
          <div key={a} style={{ display: 'flex', justifyContent: 'space-between', padding: `${8 * u}px 0`, borderBottom: `${1 * u}px dashed #d6d0c0` }}><span>{a}</span><span>{b}</span></div>
        ))}
        <div style={{ flex: 1 }} />
        <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 900, fontSize: 22 * u, color: '#1d2b3a', margin: `${12 * u}px 0` }}><span>Total</span><span>$14</span></div>
        <div style={{ display: 'flex', gap: 8 * u, marginBottom: 10 * u }}>
          <div style={{ flex: 1, textAlign: 'center', padding: 9 * u, borderRadius: 8 * u, background: '#1f7a4d', color: 'white', fontWeight: 700 }}>Cash</div>
          <div style={{ flex: 1, textAlign: 'center', padding: 9 * u, borderRadius: 8 * u, border: `${2 * u}px solid #1f7a4d`, color: '#1f7a4d', fontWeight: 700 }}>Bank</div>
        </div>
        <div style={{ padding: 13 * u, borderRadius: 10 * u, background: '#ffd23f', color: '#1d2b3a', fontWeight: 900, textAlign: 'center', fontSize: 19 * u }}>BUY NOW</div>
      </div>
    </div>
  );
}

export function Screenshot({ frame, B, L, ch }: SceneProps) {
  const s = B.screenshot;
  const G = screenshotLayout(L);
  const fps = L.fps;
  const P = L.portrait;

  // The screenshot: in from the top, then down into the composer.
  const inK = pop(frame, s.image, fps, { damping: 12, stiffness: 150 });
  const toComposer = interpolate(frame, [s.hover, s.drop], [0, 1], { ...clamp, easing: (t) => t * t * (3 - 2 * t) });
  const likeK = pop(frame, s.like, fps, { damping: 8, stiffness: 260 });
  const shotScale = (1 - 0.62 * toComposer) * (0.7 + 0.3 * inK);
  const shotY = G.shot.y + (1 - inK) * -500 + toComposer * (G.composer.y + (P ? 120 : 90) - G.shot.y);
  const shotX = G.shot.x + toComposer * (P ? 0 : -40);
  const dropped = frame >= s.drop;

  const chars = typed(frame, s.drop + 4, ASK.length, ASK.length / ((s.send - 2 - (s.drop + 4)) / fps), fps);
  const sent = frame >= s.send + 2;
  const resultK = pop(frame, s.result, fps, { damping: 13, stiffness: 160 });
  const files = ['html/index.html', 'html/style.css', 'html/script.js'];
  const fileStep = Math.max(1, (s.result - s.send - 6) / 3);

  return (
    <>
      {/* The composer, with the screenshot on it, and then the request sent. */}
      <Place frame={frame} at={s.hover - 6} out={s.result - 4} x={G.composer.x} y={G.composer.y} w={G.composer.w} scale={L.ui}>
        <Composer
          mode="build" framework="QBCore" probe="screenshot.send"
          dropping={frame >= s.hover && !dropped}
          shots={dropped && !sent ? [{ src: SHOT, caption: SHOT_CAPTION }] : []}
          text={sent ? '' : ASK.slice(0, chars)}
          placeholder={dropped && !sent ? 'Say what this UI does — e.g. "a shop menu: browse items, buy with cash or bank"' : 'Describe your script — English or Bulgarian'}
          caret={dropped && !sent ? frame : null}
          showPlan planOn={false}
          sendLabel="Generate"
          sendPressed={frame >= s.send - 1 && frame <= s.send + 3}
          sendGlow={chars >= ASK.length && frame < s.send}
        />
      </Place>

      {/* The screenshot itself. */}
      {frame >= s.image - 1 && !dropped && (
        <div style={{
          position: 'absolute', left: shotX, top: shotY, width: G.shot.w,
          transform: `scale(${shotScale}) rotate(${(1 - inK) * 8 - toComposer * 3}deg)`, transformOrigin: 'center top',
          borderRadius: 18, overflow: 'hidden', border: '6px solid rgba(255,255,255,0.9)',
          boxShadow: `0 40px 90px -20px rgba(0,0,0,0.9), 0 0 ${60 * Math.min(1, likeK)}px rgba(249,115,22,${0.5 * Math.min(1, likeK)})`,
        }}>
          <Img src={staticFile(SHOT)} style={{ width: '100%', display: 'block' }} />
          {/* A camera flash as it is taken. */}
          <div style={{ position: 'absolute', inset: 0, background: 'white', opacity: Math.max(0, 1 - (frame - s.image) / 8) }} />
        </div>
      )}

      {/* Sent: the build writes the page… */}
      <Place frame={frame} at={s.send + 3} out={s.result - 4} x={G.composer.x} y={G.thread} w={G.composer.w} scale={L.ui} from="left">
        <StreamingRow label="Generating your script…"
          files={files.slice(0, Math.min(3, 1 + Math.floor((frame - s.send - 4) / fileStep))).map((n, i) => ({ name: n, done: frame >= s.send + 4 + (i + 1) * fileStep }))} />
      </Place>

      {/* …a shop UI like the one in the screenshot. */}
      {frame >= s.result - 1 && (
        <div style={{
          position: 'absolute', left: G.result.x, top: G.result.y,
          transform: `perspective(1800px) rotateX(${(1 - resultK) * 24}deg) translateY(${(1 - resultK) * 200}px) scale(${0.86 + 0.14 * resultK})`,
          transformOrigin: 'center top', opacity: Math.min(1, resultK * 1.5),
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 18 }}>
            <span className="badge badge-green" style={{ fontSize: P ? 26 : 24, padding: '8px 16px' }}><Icon name="check" /> html/index.html · style.css · script.js</span>
          </div>
          <BuiltShop w={G.result.w} />
          {/* The screenshot it was built from, small, for comparison. */}
          <div style={{
            position: 'absolute', ...(P ? { left: -4, top: 655 } : { right: -6, top: 560 }), width: P ? 330 : 300,
            transform: `rotate(${P ? 4 : -4}deg) scale(${pop(frame, s.result + 8, fps, { damping: 12, stiffness: 180 })})`,
            borderRadius: 12, overflow: 'hidden', border: '5px solid rgba(255,255,255,0.9)', boxShadow: '0 20px 50px rgba(0,0,0,0.8)',
          }}>
            <Img src={staticFile(SHOT)} style={{ width: '100%', display: 'block' }} />
          </div>
        </div>
      )}
      <Sparks frame={frame} at={s.drop} x={G.composer.x + G.composer.w / 2} y={G.composer.y + (P ? 150 : 110)} count={20} power={0.8} seed={61} />
      <Sparks frame={frame} at={s.send} x={G.sendBtn.x} y={G.sendBtn.y} count={24} power={0.9} seed={62} />
      <Sparks frame={frame} at={s.result} x={G.result.x + G.result.w / 2} y={G.result.y + 300} count={34} power={1.2} seed={63} />
    </>
  );
}

export function screenshotSteps(B: Beats, L: Layout): { start: { x: number; y: number; scale: number; facing: 1 | -1 }; steps: Step[] } {
  const s = B.screenshot;
  const G = screenshotLayout(L);
  const P = L.portrait;
  const deep = G.scale * 0.62;
  const send = standToHit(G.sendBtn.x, G.sendBtn.y, deep, 1);
  const steps: Step[] = [
    { kind: 'look', f0: 0, f1: s.drop, look: P ? -0.4 : 0.8 },
    { kind: 'mood', f0: s.like - 2, f1: s.like + 20, expression: 'happy' },
    { kind: 'hop', at: s.like, height: 40 },
    { kind: 'point', f0: s.hover - 4, f1: s.drop + 4, angle: P ? -150 : -110 },
    { kind: 'jump', f0: s.send - 15, f1: s.send - 1, x: send.x, y: send.y, height: P ? 70 : 150, scale: deep },
    { kind: 'face', at: s.send - 1, facing: 1 },
    { kind: 'hit', at: s.send },
    { kind: 'jump', f0: s.send + 7, f1: s.send + 21, x: G.home.x, y: G.home.y, height: 70, scale: G.scale },
    { kind: 'face', at: s.send + 22, facing: P ? -1 : 1 },
    { kind: 'mood', f0: s.result, f1: s.end, expression: 'happy' },
  ];
  return { start: { ...G.home, scale: G.scale, facing: P ? -1 : 1 }, steps };
}
