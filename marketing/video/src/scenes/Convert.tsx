// 6. Convert: four lines of the replayed build's ESX server.lua (the real
// file, frontend-react/src/lib/demos/coffeeShop.ts) turn into their QBCore
// form when the mascot strikes "Convert to QBCore". The QBCore lines are
// written for the video with qb-core's own API (docs/framework-research/
// qbcore.md R1, R4, R11 and the callbacks section); README.md says so.
import { interpolate } from 'remotion';
import { COFFEE_SHOP } from '../../../../frontend-react/src/lib/demos/coffeeShop';
import { lineHtml } from '../../../../frontend-react/src/components/home/code';
import { clamp, pop, ramp } from '../lib/anim';
import type { Step } from '../lib/choreo';
import type { Beats } from '../lib/beats';
import type { Layout } from '../lib/layout';
import { standToHit } from '../components/Mascot';
import { Flash, Sparks } from '../components/Fx';
import { Composer, Icon } from '../components/ui';
import { Place, type SceneProps } from './common';

const SERVER = COFFEE_SHOP.files.find((f) => f.name === 'server.lua')!.content.split('\n');
/** server.lua's lines 1, 23, 25 and 43, and the same lines for QBCore. */
const ROWS: { n: number; esx: string; qb: string }[] = [
  { n: 1, esx: SERVER[0], qb: "local QBCore = exports['qb-core']:GetCoreObject()" },
  { n: 23, esx: SERVER[22], qb: "QBCore.Functions.CreateCallback('coffee_counter:buy', function(source, cb)" },
  { n: 25, esx: SERVER[24], qb: '    local Player = QBCore.Functions.GetPlayer(src)' },
  { n: 43, esx: SERVER[42], qb: "        local cash = Player.Functions.GetMoney('cash')" },
];
const ZIP = `${COFFEE_SHOP.folder}.zip · ${COFFEE_SHOP.files.length} files`;

export function convertLayout(L: Layout) {
  return L.portrait
    ? {
      code: { x: 50, y: 300, w: 980, font: 21 }, composer: { x: 60, y: 650, w: 960 },
      sendBtn: { x: 836, y: 1011 }, home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    }
    : {
      code: { x: 640, y: 110, w: 1082, font: 21 }, composer: { x: 640, y: 470, w: 1082 },
      sendBtn: { x: 1565, y: 800 }, home: { x: L.mascot.x, y: L.floor }, scale: L.mascot.scale,
    };
}

function Row({ html, k, glow }: { html: string; k: number; glow: number }) {
  return (
    <span style={{
      display: 'block', whiteSpace: 'pre', transform: `translateY(${k * 18}px)`, opacity: 1 - Math.abs(k),
      filter: Math.abs(k) > 0.05 ? `blur(${Math.abs(k) * 6}px)` : undefined,
      textShadow: glow > 0 ? `0 0 ${18 * glow}px rgba(52,211,153,${0.8 * glow})` : undefined,
    }} dangerouslySetInnerHTML={{ __html: html || ' ' }} />
  );
}

export function Convert({ frame, B, L, ch }: SceneProps) {
  const c = B.convert;
  const G = convertLayout(L);
  const fps = L.fps;
  const P = L.portrait;
  const codeIn = pop(frame, c.code, fps, { damping: 13, stiffness: 170 });
  const morphed = frame >= c.morph + 3;
  const scan = interpolate(frame, [c.morph, c.morph + 4 * 4 + 6], [0, 1], clamp);
  const done = interpolate(frame, [c.done, c.done + 5, c.done + 26], [0, 1, 0.45], clamp);
  const badgeFlip = interpolate(frame, [c.morph + 6, c.morph + 14], [0, 1], clamp);

  return (
    <>
      {/* server.lua, ESX then QBCore. */}
      <div style={{
        position: 'absolute', left: G.code.x, top: G.code.y, width: G.code.w,
        transform: `translateY(${(1 - codeIn) * 120}px) scale(${0.92 + 0.08 * codeIn})`, transformOrigin: 'center top',
        opacity: Math.min(1, codeIn * 1.5),
      }}>
        <figure className="frame" style={{ margin: 0, boxShadow: done > 0 ? `0 0 0 ${3 * done}px rgba(52,211,153,${0.7 * done}), 0 30px 80px -30px rgba(0,0,0,0.9)` : undefined }}>
          <div className="frame-bar" style={{ fontSize: P ? 24 : 22, padding: P ? '14px 20px' : '12px 18px', gap: 12 }}>
            <Icon name="code" />
            <span className="truncate"><b>server.lua</b> · {COFFEE_SHOP.folder}</span>
            <span style={{ flex: 1 }} />
            <span style={{ position: 'relative', display: 'inline-block', perspective: 400 }}>
              <span className="fw-badge fw-esx" style={{ display: 'inline-block', fontSize: P ? 22 : 20, transform: `rotateX(${badgeFlip * 90}deg)`, opacity: badgeFlip < 0.5 ? 1 : 0 }}>ESX</span>
              <span className="fw-badge fw-qbcore" style={{ position: 'absolute', right: 0, top: 0, fontSize: P ? 22 : 20, transform: `rotateX(${(1 - badgeFlip) * -90}deg)`, opacity: badgeFlip >= 0.5 ? 1 : 0, whiteSpace: 'nowrap' }}>QBCore</span>
            </span>
          </div>
          <pre className="catch-code" style={{ fontSize: G.code.font, padding: '16px 0', position: 'relative', overflow: 'hidden' }}>
            <code>
              {ROWS.map((r, i) => {
                const at = c.morph + i * 4;
                const t = frame - at;
                // Out (0 → -1) over 4 frames, then the new line in (1 → 0) over 5.
                const k = t < 0 ? 0 : t < 4 ? -t / 4 : t < 9 ? 1 - (t - 4) / 5 : 0;
                const html = lineHtml(t < 4 ? r.esx : r.qb, 'lua');
                return (
                  <span key={r.n}>
                    {i > 0 && <span className="code-line" style={{ color: 'var(--faint)', paddingLeft: 22 }}>⋯</span>}
                    <span className="code-line" style={{ paddingLeft: 22, background: t >= 4 && t < 30 ? `rgba(52,211,153,${0.12 * (1 - (t - 4) / 26)})` : undefined }}>
                      <Row html={html} k={k} glow={t >= 4 ? Math.max(0, 1 - (t - 4) / 14) : 0} />
                    </span>
                  </span>
                );
              })}
            </code>
            {scan > 0 && scan < 1 && (
              <div style={{
                position: 'absolute', left: 0, right: 0, top: `${scan * 100}%`, height: 6, marginTop: -3,
                background: 'linear-gradient(90deg, transparent, #f97316 20%, #fde68a 50%, #f97316 80%, transparent)',
                boxShadow: '0 0 24px 6px rgba(249,115,22,0.6)',
              }} />
            )}
          </pre>
        </figure>
      </div>

      <Place frame={frame} at={c.code + 8} x={G.composer.x} y={G.composer.y} w={G.composer.w} scale={L.ui}>
        <Composer
          mode="convert" framework="QBCore" from="ESX" probe="convert.send"
          toGlow={frame >= c.framework - 2 && frame < c.hit ? 'QBCore' : null}
          convertZip={{ label: ZIP, kind: 'Whole resource' }}
          text="" placeholder="Anything to keep in mind? (optional)"
          sendLabel="Convert to QBCore"
          sendPressed={frame >= c.hit - 1 && frame <= c.hit + 3}
          sendGlow={frame >= c.framework + 4 && frame < c.hit}
        />
      </Place>

      <Sparks frame={frame} at={c.hit} x={G.sendBtn.x} y={G.sendBtn.y} count={28} power={1} seed={81} />
      <Sparks frame={frame} at={c.morph + 8} x={G.code.x + G.code.w * 0.5} y={G.code.y + (P ? 150 : 140)} count={30} power={1.1} seed={82} spread={1.4} />
      <Flash frame={frame} at={c.morph} color="#f97316" strength={0.16} frames={8} />
      {morphed && <Sparks frame={frame} at={c.done} x={G.code.x + G.code.w - 80} y={G.code.y + 30} count={18} power={0.7} seed={83} />}
    </>
  );
}

export function convertSteps(B: Beats, L: Layout): { start: { x: number; y: number; scale: number; facing: 1 | -1 }; steps: Step[] } {
  const c = B.convert;
  const G = convertLayout(L);
  const P = L.portrait;
  const deep = G.scale * 0.62;
  const send = standToHit(G.sendBtn.x, G.sendBtn.y, deep, 1);
  const steps: Step[] = [
    { kind: 'look', f0: 0, f1: c.framework, look: P ? -0.5 : 0.8 },
    { kind: 'point', f0: c.framework - 4, f1: c.framework + 12, angle: P ? -140 : -110 },
    { kind: 'jump', f0: c.hit - 15, f1: c.hit - 1, x: send.x, y: send.y, height: P ? 80 : 150, scale: deep },
    { kind: 'face', at: c.hit - 1, facing: 1 },
    { kind: 'hit', at: c.hit },
    { kind: 'jump', f0: c.hit + 8, f1: c.hit + 22, x: G.home.x, y: G.home.y, height: 70, scale: G.scale },
    { kind: 'face', at: c.hit + 23, facing: P ? -1 : 1 },
    { kind: 'mood', f0: c.done - 2, f1: c.end, expression: 'happy' },
    { kind: 'hop', at: c.done, height: 40 },
  ];
  return { start: { ...G.home, scale: G.scale, facing: P ? -1 : 1 }, steps };
}
