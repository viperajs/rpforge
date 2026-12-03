// 9. The end card: the mark and wordmark, the address, the home page's
// framework strip (pages/Home.tsx fw-strip, with its notes) and its closing
// call to action ("Start with one free credit", the hero's note and the
// Open ScriptForge button), which the mascot strikes last.
import { Img, interpolate, staticFile } from 'remotion';
import { clamp, pop, shake } from '../lib/anim';
import type { Step } from '../lib/choreo';
import type { Beats } from '../lib/beats';
import type { Layout } from '../lib/layout';
import { standToHit } from '../components/Mascot';
import { Flash, Sparks } from '../components/Fx';
import { FRAMEWORKS, FwMark, Icon, UI, Wordmark } from '../components/ui';
import type { SceneProps } from './common';

/** pages/Home.tsx FRAMEWORK_NOTE. */
const NOTE: Record<string, string> = { QBCore: 'qb-core', ESX: 'es_extended', Qbox: 'qbx_core', Standalone: 'No framework' };

/** The button stands apart from the heading and its note, low enough that the
 * robot's head stays under the note when it strikes (`deep` is its size there,
 * a share of `scale`); the robot keeps to the right of the text in both cuts. */
export function endLayout(L: Layout) {
  return L.portrait
    ? {
      cx: 540, mark: { cy: 425, w: 400 }, word: { y: 540, size: 116 }, url: { y: 690, size: 58 },
      strip: { y: 800, w: 1000, scale: 1.6 }, cta: { y: 925, w: 960, scale: 1.5 }, button: { x: 540, y: 1210 },
      home: { x: 905, y: L.floor }, scale: 0.82, deep: 0.75, jump: 14,
    }
    : {
      cx: 960, mark: { cy: 155, w: 340 }, word: { y: 250, size: 104 }, url: { y: 382, size: 52 },
      strip: { y: 485, w: 1040, scale: 1.3 }, cta: { y: 600, w: 1000, scale: 1.3 }, button: { x: 960, y: 890 },
      home: { x: 1600, y: L.floor }, scale: L.mascot.scale, deep: 0.58, jump: 30,
    };
}

export function End({ frame, B, L }: SceneProps) {
  const e = B.end;
  const G = endLayout(L);
  const fps = L.fps;
  const P = L.portrait;
  const markK = pop(frame, e.logo, fps, { damping: 10, stiffness: 160 });
  const wordK = pop(frame, e.logo + 4, fps, { damping: 11, stiffness: 200 });
  const urlK = pop(frame, e.url, fps, { damping: 10, stiffness: 220 });
  const startK = pop(frame, e.start, fps, { damping: 12, stiffness: 190 });
  const buttonK = pop(frame, e.start + 4, fps, { damping: 12, stiffness: 190 });
  const creditK = interpolate(frame, [e.credit - 2, e.credit + 5, e.credit + 30], [0, 1, 0.55], clamp);
  const hitK = interpolate(frame, [e.hit, e.hit + 3, e.hit + 30], [0, 1, 0.4], clamp);
  const q = shake(frame, e.hit, 12, 12);
  const fwK = (i: number) => pop(frame, e.frameworks + i * 4, fps, { damping: 11, stiffness: 230 });

  return (
    <div style={{ position: 'absolute', inset: 0, transform: `translate(${q.x}px, ${q.y}px)` }}>
      {/* A glow behind the logo. */}
      <div style={{
        position: 'absolute', left: G.cx - 520, top: G.mark.cy - 360, width: 1040, height: 720,
        background: 'radial-gradient(ellipse at center, rgba(249,115,22,0.28), transparent 62%)', opacity: markK,
      }} />
      <div style={{
        position: 'absolute', left: G.cx - G.mark.w / 2, top: G.mark.cy - G.mark.w / 4, width: G.mark.w, height: G.mark.w / 2,
        transform: `scale(${0.4 + 0.6 * markK}) rotate(${(1 - markK) * -14}deg)`, opacity: Math.min(1, markK * 1.6),
        filter: 'drop-shadow(0 0 40px rgba(249,115,22,0.55))',
      }}>
        <Img src={staticFile('brand/logo-mark.png')} style={{ width: '100%', height: '100%' }} />
      </div>
      <div style={{
        position: 'absolute', left: G.cx, top: G.word.y, transform: `translateX(-50%) scale(${1.4 - 0.4 * wordK})`,
        transformOrigin: 'center top', opacity: Math.min(1, wordK * 2), whiteSpace: 'nowrap',
      }}>
        <Wordmark size={G.word.size} />
      </div>

      {/* The address. */}
      {frame >= e.url - 1 && (
        <div style={{
          position: 'absolute', left: G.cx, top: G.url.y, transform: `translateX(-50%) scale(${0.6 + 0.4 * urlK})`,
          opacity: Math.min(1, urlK * 1.8), display: 'flex', alignItems: 'center', gap: 18, whiteSpace: 'nowrap',
          padding: P ? '14px 34px' : '12px 30px', borderRadius: 999, border: '2px solid rgba(249,115,22,0.55)',
          background: 'rgba(20,20,28,0.85)', boxShadow: '0 0 40px rgba(249,115,22,0.25)',
          fontFamily: '"JetBrains Mono", monospace', fontWeight: 700, fontSize: G.url.size, color: '#fdba74',
        }}>
          rpforge.co
          <span style={{ display: 'flex', fontSize: G.url.size * 0.7, color: '#f97316' }}><Icon name="arrowRight" /></span>
        </div>
      )}

      {/* QBCore · ESX · Qbox · Standalone: the home page's strip. */}
      {frame >= e.frameworks - 1 && (
        <div style={{ position: 'absolute', left: G.cx - G.strip.w / 2, top: G.strip.y }}>
          <UI width={G.strip.w / G.strip.scale} scale={G.strip.scale}>
            <ul className="fw-strip" aria-label="Supported frameworks" data-probe="end.strip">
              {FRAMEWORKS.map((fw, i) => (
                <li key={fw} style={{ opacity: Math.min(1, fwK(i) * 1.6), transform: `translateY(${(1 - fwK(i)) * 24}px)` }}>
                  <div className="fw-cell">
                    <FwMark fw={fw} size={26} />
                    <span className="min-w-0">
                      <span className="block font-display font-semibold leading-tight">{fw}</span>
                      <span className="mono block text-xs text-muted">{NOTE[fw]}</span>
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          </UI>
        </div>
      )}

      {/* The closing call to action. */}
      {frame >= e.start - 1 && (
        <div style={{
          position: 'absolute', left: G.cx - G.cta.w / 2, top: G.cta.y,
          transform: `translateY(${(1 - startK) * 60}px)`, opacity: Math.min(1, startK * 1.6),
        }}>
          <UI width={G.cta.w / G.cta.scale} scale={G.cta.scale}>
            <div className="text-center">
              <h2 className="h-section" data-probe="end.heading" style={{ fontSize: P ? 38 : 40 }}>
                Start with <span style={creditK ? { color: `rgba(253,186,116,${0.6 + 0.4 * creditK})`, textShadow: `0 0 ${22 * creditK}px rgba(249,115,22,0.85)` } : undefined}>one free credit</span>
              </h2>
              <p className="mt-2 text-muted" data-probe="end.note" style={{ fontSize: P ? 17 : 16 }}>1 free credit when you verify your email.</p>
            </div>
          </UI>
        </div>
      )}
      {frame >= e.start + 3 && (
        <div style={{
          position: 'absolute', left: G.button.x, top: G.button.y, whiteSpace: 'nowrap',
          transform: `translate(-50%, -50%) translateY(${(1 - buttonK) * 50}px) scale(${G.cta.scale})`,
          opacity: Math.min(1, buttonK * 1.6),
        }}>
          <span className="btn-primary btn-lg" data-probe="end.button" style={{
            transform: frame >= e.hit - 1 && frame <= e.hit + 3 ? 'scale(0.94)' : undefined,
            boxShadow: hitK ? `0 0 0 ${5 * hitK}px rgba(249,115,22,0.3), 0 12px ${44 * hitK}px -6px rgba(249,115,22,1)` : undefined,
          }}>
            <Icon name="sparkles" /> Open ScriptForge
          </span>
        </div>
      )}

      <Sparks frame={frame} at={e.logo + 2} x={G.cx} y={G.mark.cy} count={44} power={1.3} seed={121} spread={1.6} />
      <Sparks frame={frame} at={e.url} x={G.cx} y={G.url.y + 40} count={20} power={0.7} seed={122} />
      <Sparks frame={frame} at={e.hit} x={G.button.x + (P ? 150 : 130)} y={G.button.y} count={50} power={1.4} seed={123} spread={1.4} />
      <Flash frame={frame} at={e.logo} strength={0.35} frames={10} origin={{ x: G.cx, y: G.mark.cy }} radius={L.portrait ? 620 : 700} />
      <Flash frame={frame} at={e.hit} strength={0.4} frames={10} origin={G.button} radius={L.portrait ? 560 : 640} />
    </div>
  );
}

export function endSteps(B: Beats, L: Layout): { start: { x: number; y: number; scale: number; facing: 1 | -1 }; steps: Step[] } {
  const e = B.end;
  const G = endLayout(L);
  const P = L.portrait;
  const deep = G.scale * G.deep;
  // The blow lands on the button's right end, struck from its right.
  const hit = standToHit(G.button.x + (P ? 150 : 130), G.button.y, deep, -1);
  const steps: Step[] = [
    { kind: 'mood', f0: 0, f1: e.end, expression: 'happy' },
    { kind: 'look', f0: 0, f1: e.start, look: -0.5 },
    // In 16:9 it lands here from the checker's left side, still facing its leap.
    { kind: 'face', at: e.logo + 4, facing: -1 },
    { kind: 'hop', at: e.logo + 2, height: 50 },
    { kind: 'point', f0: e.url - 2, f1: e.frameworks + 14, angle: -150 },
    { kind: 'jump', f0: e.hit - 15, f1: e.hit - 1, x: hit.x, y: hit.y, height: G.jump, scale: deep },
    { kind: 'face', at: e.hit - 1, facing: -1 },
    { kind: 'hit', at: e.hit },
    { kind: 'jump', f0: e.hit + 9, f1: e.hit + 23, x: G.home.x, y: G.home.y, height: G.jump, scale: G.scale },
    { kind: 'face', at: e.hit + 24, facing: -1 },
    { kind: 'wave', f0: e.hit + 26, f1: e.end - 4 },
  ];
  return { start: { ...G.home, scale: G.scale, facing: P ? -1 : 1 }, steps };
}
