// 1. The problem: an empty server, a list of things it needs and no way to
// write them, a bought script that throws errors, an ESX script on a QBCore
// server. None of this is RP Forge's UI: it is the player's own server.
import { clamp, pop, ramp, shake } from '../lib/anim';
import { interpolate } from 'remotion';
import type { Step } from '../lib/choreo';
import { Icon, FwMark } from '../components/ui';
import { Window, type SceneProps } from './common';
import type { Beats } from '../lib/beats';
import type { Layout } from '../lib/layout';

const ERRORS = [
  "SCRIPT ERROR: @shop/server.lua:42: attempt to index a nil value (local 'Player')",
  "Error parsing script @shop/client.lua in resource shop: @shop/client.lua:88: unexpected symbol near ')'",
  'Failed to load script client.lua.',
  '> handler (@shop/server.lua:42)',
  "SCRIPT ERROR: @shop/server.lua:42: attempt to index a nil value (local 'Player')",
  "SCRIPT ERROR: @shop/server.lua:17: attempt to call a nil value (field 'GetPlayerData')",
  '> fn (@shop/server.lua:17)',
  "SCRIPT ERROR: @shop/server.lua:42: attempt to index a nil value (local 'Player')",
];
const STARTUP = [
  'Started resource sessionmanager',
  'Started resource spawnmanager',
  'Started resource mapmanager',
  'Started resource shop',
];

/** A cart in the site's icon style (Icon has none). */
function CartIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" style={{ width: '1em', height: '1em' }}>
      <path d="M3 4h2.2l2.3 11h10.8l2-8H6.3" /><circle cx="9.5" cy="19" r="1.4" /><circle cx="17" cy="19" r="1.4" />
    </svg>
  );
}

const NEEDS: { label: string; icon: React.ReactNode }[] = [
  { label: 'a script', icon: <Icon name="code" /> },
  { label: 'a job', icon: <Icon name="building" /> },
  { label: 'a heist', icon: <Icon name="lock" /> },
  { label: 'a shop', icon: <CartIcon /> },
];

export function Problem({ frame, B, L }: SceneProps) {
  const p = B.problem;
  const P = L.portrait;
  const fps = L.fps;

  // Beat 1–2: the server, what it needs, the empty editor.
  const beat12Out = ramp(frame, p.bought - 6, p.bought + 4);
  const cardK = pop(frame, p.card, fps, { damping: 12, stiffness: 160 });
  const zeroK = pop(frame, p.zero, fps, { damping: 8, stiffness: 260 });
  const shrinkK = P ? ramp(frame, p.needs[0] - 10, p.needs[0] + 4) : 0;
  const card = P
    ? { x: 70, y: 330 - shrinkK * 50, w: 940, scale: 1 - shrinkK * 0.12 }
    : { x: 650, y: 130, w: 1000, scale: 1 };
  const editorK = pop(frame, p.editor, fps, { damping: 14, stiffness: 180 });
  const caretOn = Math.floor(frame / 12) % 2 === 0;

  // Beat 3: a bought script, and the errors it throws.
  const zipK = pop(frame, p.bought + 2, fps, { damping: 9, stiffness: 200 });
  const zipFall = interpolate(frame, [p.bought, p.drop], [-700, 0], { ...clamp, easing: (t) => t * t });
  const beat3Out = ramp(frame, p.esx - 8, p.esx + 2);
  const consoleK = pop(frame, p.spam - 4, fps, { damping: 14, stiffness: 200 });
  const lines = Math.max(0, Math.floor((frame - p.spam) / 2.2));
  const bad = frame >= p.errors - 2;
  const quake = shake(frame, p.errors, P ? 26 : 22, 16);

  // Beat 4: an ESX script, a QBCore server.
  const esxK = pop(frame, p.esx, fps, { damping: 12, stiffness: 170 });
  const qbK = pop(frame, p.qbcore, fps, { damping: 12, stiffness: 170 });
  const clash = frame >= p.clash;
  const clashK = pop(frame, p.clash, fps, { damping: 7, stiffness: 300 });
  const recoil = clash ? Math.sin(Math.min(1, (frame - p.clash) / 10) * Math.PI) * 50 : 0;
  const clashShake = shake(frame, p.clash, P ? 22 : 18, 14);

  const text = P ? 30 : 26;
  const allShake = { x: quake.x + clashShake.x, y: quake.y + clashShake.y };

  return (
    <div style={{ position: 'absolute', inset: 0, transform: `translate(${allShake.x}px, ${allShake.y}px)` }}>
      {/* The server, with nobody on it. */}
      {beat12Out < 1 && (
        <div style={{
          position: 'absolute', left: card.x, top: card.y, width: card.w,
          transform: `scale(${(0.85 + 0.15 * cardK) * card.scale}) translateY(${(1 - cardK) * 60 - beat12Out * 120}px)`,
          transformOrigin: 'center top', opacity: Math.min(1, cardK * 1.5) * (1 - beat12Out),
        }}>
          <Window title={<><Icon name="server" /> Your FiveM server</>}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 34, padding: P ? '26px 36px 30px' : '22px 36px 26px' }}>
              <div style={{
                fontFamily: 'Outfit, system-ui, sans-serif', fontWeight: 800, fontSize: P ? 250 : 190, lineHeight: 0.9,
                color: '#f0f0f5', transform: `scale(${0.7 + 0.3 * zeroK})`, transformOrigin: 'center',
                textShadow: zeroK > 0.1 ? `0 0 ${50 * zeroK}px rgba(239,68,68,0.55)` : undefined,
              }}>0</div>
              <div>
                <div style={{ fontFamily: 'Outfit, system-ui, sans-serif', fontWeight: 700, fontSize: P ? 84 : 66, color: '#f0f0f5', lineHeight: 1 }}>players</div>
                <div style={{ marginTop: 14, display: 'flex', alignItems: 'center', gap: 12, fontSize: text * 0.9, color: '#a1a1aa', fontFamily: '"JetBrains Mono", monospace' }}>
                  <span style={{ width: 14, height: 14, borderRadius: 7, background: '#34d399', boxShadow: '0 0 12px #34d399' }} />
                  server running
                </div>
              </div>
            </div>
          </Window>
        </div>
      )}

      {/* What it needs: four empty slots. */}
      {beat12Out < 1 && NEEDS.map((n, i) => {
        const k = pop(frame, p.needs[i], fps, { damping: 10, stiffness: 220 });
        if (frame < p.needs[i] - 1) return null;
        const dim = ramp(frame, p.cant, p.cant + 10) * 0.55;
        const pos = P
          ? { x: 70 + (i % 2) * 480, y: 690 + Math.floor(i / 2) * 175, w: 460, h: 155 }
          : { x: 610 + i * 302, y: 540, w: 284, h: 200 };
        return (
          <div key={n.label} style={{
            position: 'absolute', left: pos.x, top: pos.y, width: pos.w, height: pos.h,
            transform: `scale(${0.6 + 0.4 * k}) rotate(${(1 - k) * (i % 2 ? 8 : -8)}deg) translateY(${-beat12Out * 160}px)`,
            opacity: Math.min(1, k * 1.6) * (1 - dim) * (1 - beat12Out),
            border: '3px dashed rgba(249,115,22,0.55)', borderRadius: 22, background: 'rgba(249,115,22,0.06)',
            display: 'flex', flexDirection: P ? 'row' : 'column', alignItems: 'center', justifyContent: 'center', gap: P ? 22 : 14,
            fontFamily: 'Outfit, system-ui, sans-serif', fontWeight: 700, fontSize: P ? 54 : 44, color: '#f0f0f5',
          }}>
            <span style={{ color: '#ff8a3d', fontSize: P ? 64 : 62, display: 'flex' }}>{n.icon}</span>
            {n.label}
          </div>
        );
      })}

      {/* …and you can't write it: an empty file and a blinking caret. */}
      {beat12Out < 1 && frame >= p.editor - 1 && (
        <div style={{
          position: 'absolute', left: P ? 100 : 720, top: P ? 640 : 380, width: P ? 880 : 900,
          transform: `translateY(${(1 - editorK) * 260 - beat12Out * 200}px) rotate(${(1 - editorK) * -4}deg)`,
          opacity: Math.min(1, editorK * 1.5) * (1 - beat12Out),
        }}>
          <Window title="new_script.lua">
            <div style={{ padding: '18px 0 22px', fontFamily: '"JetBrains Mono", monospace', fontSize: text, lineHeight: 1.6, background: '#0c0c11' }}>
              {(P ? [1, 2, 3, 4, 5, 6] : [1, 2, 3, 4, 5]).map((n) => (
                <div key={n} style={{ display: 'flex', gap: 26, padding: '0 26px' }}>
                  <span style={{ color: '#52525b', width: 24, textAlign: 'right' }}>{n}</span>
                  {n === 1 && <span style={{ width: 4, height: text * 1.25, background: caretOn ? '#f97316' : 'transparent', marginTop: 3 }} />}
                </div>
              ))}
            </div>
          </Window>
        </div>
      )}

      {/* A script you bought… */}
      {frame >= p.bought && beat3Out < 1 && (
        <div style={{
          position: 'absolute', left: P ? 300 : 700, top: P ? 290 : 120, width: P ? 480 : 440,
          transform: `translateY(${zipFall - beat3Out * 140}px) scale(${0.9 + 0.1 * zipK})`,
          opacity: 1 - beat3Out,
        }}>
          <div className="card" style={{ display: 'flex', alignItems: 'center', gap: 22, padding: '24px 28px', fontSize: P ? 40 : 36, borderRadius: 22 }}>
            <span style={{ fontSize: P ? 60 : 54, color: '#ff8a3d', display: 'flex' }}><Icon name="archive" /></span>
            <span style={{ fontFamily: '"JetBrains Mono", monospace', fontWeight: 700, color: '#f0f0f5' }}>shop.zip</span>
          </div>
        </div>
      )}

      {/* …throws errors. */}
      {frame >= p.spam - 5 && beat3Out < 1 && (
        <div style={{
          position: 'absolute', left: P ? 50 : 600, top: P ? 450 : 300, width: P ? 980 : 1210,
          transform: `translateY(${(1 - consoleK) * 220 - beat3Out * 160}px)`,
          opacity: Math.min(1, consoleK * 1.6) * (1 - beat3Out),
        }}>
          <Window title={<><Icon name="server" /> server console</>} tone={bad ? 'bad' : 'neutral'}>
            <div style={{
              height: P ? 470 : 500, overflow: 'hidden', padding: '16px 22px', display: 'flex', flexDirection: 'column', justifyContent: 'flex-end',
              fontFamily: '"JetBrains Mono", monospace', fontSize: P ? 26 : 24, lineHeight: 1.55,
              background: bad ? 'linear-gradient(to top, rgba(239,68,68,0.1), transparent)' : '#0c0c11',
            }}>
              {STARTUP.map((l) => <div key={l} style={{ color: '#52525b', whiteSpace: 'nowrap', flexShrink: 0 }}>{l}</div>)}
              {Array.from({ length: Math.min(lines, 40) }, (_, i) => {
                const msg = ERRORS[i % ERRORS.length];
                const isErr = !msg.startsWith('>') && !msg.startsWith('Failed');
                return (
                  <div key={i} style={{ flexShrink: 0, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', color: isErr ? '#f87171' : '#fca5a5', opacity: isErr ? 1 : 0.75 }}>
                    <span style={{ color: '#71717a' }}>[ script:shop] </span>{msg}
                  </div>
                );
              })}
            </div>
          </Window>
          {bad && (
            <div style={{
              position: 'absolute', right: P ? 30 : 36, top: P ? -34 : -30,
              transform: `scale(${pop(frame, p.errors - 2, fps, { damping: 8, stiffness: 300 })})`,
            }}>
              <span style={{
                display: 'inline-flex', alignItems: 'center', gap: 10, padding: '10px 22px', borderRadius: 99,
                background: '#ef4444', color: 'white', fontFamily: 'Outfit, system-ui, sans-serif', fontWeight: 800,
                fontSize: P ? 34 : 30, boxShadow: '0 10px 40px -8px rgba(239,68,68,0.9)',
              }}>
                <Icon name="warning" /> {Math.max(1, Math.floor(lines * 0.75))} errors
              </span>
            </div>
          )}
        </div>
      )}

      {/* An ESX script, a QBCore server. */}
      {frame >= p.esx - 1 && (
        <Plate L={L} side={-1} k={esxK} recoil={recoil} title="Your script" fw="ESX" />
      )}
      {frame >= p.qbcore - 1 && (
        <Plate L={L} side={1} k={qbK} recoil={recoil} title="Your server" fw="QBCore" />
      )}
      {clash && (
        <div style={{
          position: 'absolute', left: P ? 540 : 1215, top: P ? 640 : 440,
          transform: `translate(-50%, -50%) scale(${clashK * 1.1}) rotate(${(1 - clashK) * 90}deg)`,
          width: P ? 170 : 150, height: P ? 170 : 150, borderRadius: '50%', background: '#ef4444',
          display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'white', fontSize: P ? 90 : 84,
          boxShadow: '0 0 0 10px rgba(239,68,68,0.25), 0 0 80px rgba(239,68,68,0.8)',
        }}>
          <Icon name="close" />
        </div>
      )}
    </div>
  );
}

function Plate({ L, side, k, recoil, title, fw }: {
  L: Layout; side: -1 | 1; k: number; recoil: number; title: string; fw: 'ESX' | 'QBCore';
}) {
  const P = L.portrait;
  const w = P ? 455 : 500;
  const cx = P ? 540 : 1215;
  const gap = P ? 12 : 36;
  const x = side < 0 ? cx - gap - w : cx + gap;
  const enter = (1 - k) * side * (P ? 700 : 900);
  return (
    <div style={{
      position: 'absolute', left: x, top: P ? 400 : 200, width: w,
      transform: `translateX(${enter + side * recoil}px) rotate(${side * (1 - k) * 10}deg)`,
      opacity: Math.min(1, k * 1.5),
    }}>
      <div className="card" style={{ borderRadius: 30, padding: P ? '40px 30px 44px' : '44px 34px 48px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 24 }}>
        <div style={{ fontFamily: '"JetBrains Mono", monospace', textTransform: 'uppercase', letterSpacing: '0.12em', fontSize: P ? 28 : 26, color: '#a1a1aa' }}>{title}</div>
        <FwMark fw={fw} size={P ? 190 : 190} />
        <div style={{ fontFamily: 'Outfit, system-ui, sans-serif', fontWeight: 800, fontSize: P ? 74 : 72, color: fw === 'ESX' ? 'var(--fw-esx)' : 'var(--fw-qbcore)' }}>{fw}</div>
      </div>
    </div>
  );
}

/** The mascot in this chapter. */
export function problemSteps(B: Beats, L: Layout): { start: { x: number; y: number; scale: number; facing: 1 | -1 }; steps: Step[] } {
  const p = B.problem;
  const P = L.portrait;
  const start = { x: L.mascot.x, y: L.floor, scale: L.mascot.scale, facing: (P ? -1 : 1) as 1 | -1 };
  const steps: Step[] = [
    { kind: 'mood', f0: 0, f1: p.needs[0] - 1, expression: 'worried' },
    { kind: 'look', f0: 0, f1: p.esx, look: P ? -0.6 : 0.6 },
    { kind: 'point', f0: p.needs[0] - 4, f1: p.needs[3] + 14, angle: P ? -130 : -120 },
    { kind: 'shrug', f0: p.cant - 3, f1: p.cant + 26 },
    { kind: 'mood', f0: p.bought, f1: p.esx - 4, expression: 'surprised' },
    { kind: 'jump', f0: p.errors - 2, f1: p.errors + 10, x: L.mascot.x + (P ? 70 : -90), y: L.floor, height: 70 },
    { kind: 'look', f0: p.esx, f1: p.qbcore - 2, look: -1 },
    { kind: 'look', f0: p.qbcore - 2, f1: p.clash, look: 1 },
    { kind: 'shrug', f0: p.clash + 2, f1: p.end - 2 },
  ];
  return { start, steps };
}
