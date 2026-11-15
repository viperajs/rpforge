/**
 * Scene 4 — the quench. The glowing blade hangs over a tank of dark oil; on
 * "plunged" it drops in, steam bursts and the oil ripples; on "hardens" its
 * colour snaps from orange to cold steel-blue; from "in seconds" it rises
 * slowly out of the oil toward the camera.
 *
 * At the pivot ("straight", CUT.brand) the same blade keeps rising and grows
 * past the frame: its point sweeps up the screen and the brand scene is
 * revealed below it (Wipe). Both read bladePose(), so the hand-off is
 * seamless.
 */
import { random } from 'remotion';
import { C } from '../brand';
import { Layout, useLayout } from '../layout';
import { CUT, ws } from '../timing';
import { bump, clamp, ease, easeIn, easeOut, lerp, noise, prog, Sword } from '../art/primitives';
import { Backdrop, Stage } from './Stage';

const SURFACE = 90;           // the oil's surface line on the stage
const ZOOM = 1.04, FY = 40;   // the scene's camera (fixed, so the wipe can map stage to screen)
export const WIPE_END = CUT.brand + 0.55;

const PLUNGE = () => ws(32), HARDENS = () => ws(37), RISE = () => ws(38);

/** Where the blade is: its guard (origin) on the stage, its scale, heat and cold. */
export function bladePose(t: number, L: Layout) {
  const plunge = easeIn(prog(t, PLUNGE() - 0.06, PLUNGE() + 0.2));
  const settle = bump(t, PLUNGE() + 0.2, 9) * (t >= PLUNGE() + 0.2 ? 1 : 0);
  const rise = ease(prog(t, RISE(), CUT.brand));
  let y = lerp(-520, -425, ease(prog(t, CUT.quench, PLUNGE() - 0.06))) + 330 * plunge - 14 * settle - 520 * rise;
  let sc = 0.72 + 0.26 * rise;
  const cold = ease(prog(t, HARDENS(), HARDENS() + 0.14));
  if (t > CUT.brand) {
    // the wipe: the blade grows toward the camera and its point sweeps up the frame
    const p = prog(t, CUT.brand, WIPE_END);
    const tip0 = y + 660 * sc, top = FY - (L.stage.cy + L.stage.s * FY) / (L.stage.s * ZOOM) - 250; // 250 above the frame's top
    const scMax = L.portrait ? 18 : 34;
    sc = lerp(sc, scMax, easeOut(prog(p, 0, 0.6)));
    const tip = lerp(tip0, top, ease(p));
    y = tip - 660 * sc;
  }
  return { y, sc, heat: 1 - cold, cold };
}

/** Stage → screen, for the wipe's mask. */
const toScreen = (L: Layout, x: number, y: number) =>
  [L.stage.cx + L.stage.s * ZOOM * x, L.stage.cy + L.stage.s * FY + L.stage.s * ZOOM * (y - FY)] as const;

/** The part of the frame the blade has not yet passed (everything else shows the brand scene). */
export function wipeClip(t: number, L: Layout) {
  const { y, sc } = bladePose(t, L);
  const [tx, ty] = toScreen(L, 0, y + 660 * sc);
  const [sx, sy] = toScreen(L, 66 * sc, y + 530 * sc);
  const half = sx - tx;
  const pts = [[0, -10], [L.W, -10], [L.W, sy], [tx + half, sy], [tx, ty], [tx - half, sy], [0, sy]];
  return `polygon(${pts.map(([a, b]) => `${a.toFixed(1)}px ${b.toFixed(1)}px`).join(', ')})`;
}

export const Quench: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const pose = bladePose(t, L);
  const hit = bump(t, PLUNGE() + 0.04, 3) * (t >= PLUNGE() + 0.04 ? 1 : 0);
  const snap = bump(t, HARDENS(), 7) * (t >= HARDENS() ? 1 : 0);
  const submerged = t >= PLUNGE() && t < RISE() + 0.4;
  const dim = 1 - 0.85 * prog(t, CUT.brand - 0.25, CUT.brand + 0.2); // the tank fades as the blade takes the frame
  const tipY = pose.y + 660 * pose.sc;
  const puffs = [];
  for (let i = 0; i < 26; i++) {
    const r = (k: string) => random(`steam-${i}-${k}`);
    const t0 = PLUNGE() + 0.02 + (i < 12 ? 0.25 * r('t') : 0.3 + 1.6 * r('t'));
    const life = 1.2 + 1.2 * r('l'), p = (t - t0) / life;
    if (p < 0 || p > 1) continue;
    const x = (r('x') - 0.5) * (i < 12 ? 260 : 380) + 50 * noise(t * 0.8, i);
    const yy = SURFACE - 20 - (380 + 420 * r('h')) * easeOut(p);
    puffs.push(<circle key={i} cx={x} cy={yy} r={(50 + 140 * r('r')) * (0.4 + 0.8 * easeOut(p))} fill="url(#steam)"
      opacity={(i < 12 ? 0.85 : 0.5) * Math.sin(Math.PI * clamp(p * 1.3)) * dim} />);
  }
  const drips = [];
  if (t > RISE()) for (let i = 0; i < 6; i++) {
    const t0 = RISE() + 0.12 + i * 0.16, p = (t - t0) / 0.5;
    if (p < 0 || p > 1) continue;
    drips.push(<ellipse key={i} cx={(i % 2 ? 6 : -6)} cy={lerp(tipY, SURFACE, p * p)} rx={7} ry={11} fill="#3a2410" opacity={1 - p} />);
  }
  return (
    <Stage zoom={ZOOM} fx={0} fy={FY} bg={<Backdrop id="quench" top="#06070a" bottom="#0d0a08" glow={{ x: 0.5, y: 0.38, r: 0.5,
      color: pose.cold > 0.5 ? '#60a5fa' : C.accent, a: (0.22 * (1 - pose.cold) + 0.1 * pose.cold) * dim }} />}>
      <defs>
        <radialGradient id="oilTop" cx="0.5" cy="0.4"><stop offset="0" stopColor="#2a1c0e" /><stop offset="1" stopColor="#0b0805" /></radialGradient>
        <linearGradient id="tank" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor="#1b1d23" /><stop offset="0.35" stopColor="#2b2e36" /><stop offset="1" stopColor="#121318" /></linearGradient>
        <radialGradient id="steam"><stop offset="0" stopColor="#f4f4f5" stopOpacity={0.75} /><stop offset="0.55" stopColor="#d4d4d8" stopOpacity={0.3} /><stop offset="1" stopColor="#a1a1aa" stopOpacity={0} /></radialGradient>
        <radialGradient id="under"><stop offset="0" stopColor={C.accent} stopOpacity={0.55} /><stop offset="1" stopColor={C.accent} stopOpacity={0} /></radialGradient>
        <radialGradient id="flashW"><stop offset="0" stopColor="#ffffff" stopOpacity={0.95} /><stop offset="1" stopColor="#bfdbfe" stopOpacity={0} /></radialGradient>
        <clipPath id="aboveOil"><rect x={-3000} y={-6000} width={6000} height={6000 + SURFACE} /></clipPath>
      </defs>
      <g opacity={dim}>
        {/* the tank: back rim, the oil's surface, then (after the blade) its front wall */}
        <ellipse cx={0} cy={SURFACE} rx={372} ry={58} fill="#2f323a" />
        <ellipse cx={0} cy={SURFACE} rx={340} ry={46} fill="url(#oilTop)" />
        {submerged && <ellipse cx={0} cy={SURFACE} rx={200} ry={30} fill="url(#under)" opacity={1 - pose.cold} />}
      </g>
      <g clipPath={t < CUT.brand ? 'url(#aboveOil)' : undefined}>
        <g transform={`translate(0 ${pose.y}) rotate(180) scale(${pose.sc})`}>
          <Sword id="qblade" heat={pose.heat} cold={pose.cold} glow={pose.heat * (submerged ? 0.6 : 1)} />
        </g>
      </g>
      <g opacity={dim}>
        <path d={`M-372 ${SURFACE} A372 58 0 0 0 372 ${SURFACE} L372 ${SURFACE + 370} Q372 ${SURFACE + 430} 312 ${SURFACE + 430} L-312 ${SURFACE + 430} Q-372 ${SURFACE + 430} -372 ${SURFACE + 370} Z`} fill="url(#tank)" />
        <rect x={-372} y={SURFACE + 110} width={744} height={22} fill="#3a3d46" />
        <rect x={-372} y={SURFACE + 280} width={744} height={22} fill="#3a3d46" />
        {[0, 1, 2].map(k => {
          const p = prog(t, PLUNGE() + k * 0.18, PLUNGE() + 1.2 + k * 0.18);
          return p > 0 && p < 1 ? <ellipse key={k} cx={0} cy={SURFACE} rx={lerp(60, 320, easeOut(p))} ry={lerp(10, 44, easeOut(p))} fill="#5b3a1a" opacity={0.5 * (1 - p)} /> : null;
        })}
        {drips}
        <circle cx={0} cy={SURFACE - 40} r={320} fill="url(#flashW)" opacity={0.8 * snap} />
        <g style={{ mixBlendMode: 'screen' }}>{puffs}</g>
        <circle cx={0} cy={SURFACE} r={260} fill="url(#steam)" opacity={0.6 * hit} />
      </g>
    </Stage>
  );
};
