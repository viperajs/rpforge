/**
 * Shot 4 — the build (6–10 s). A slash wipe opens on a ground plan; a city
 * rises on it block by block while the copy changes above: "NOW IS THE /
 * PERFECT TIME", "TO BUILD YOUR OWN / RP SERVER.". On the bar the lights come
 * on, and what an RP city is made of gets pinned to the roofs one eighth at a
 * time under "CREATE A / GTA 6-LIKE / EXPERIENCE.". The camera dives into the
 * city to leave.
 */
import type { ReactNode } from 'react';
import { AbsoluteFill } from 'remotion';
import { bump, ease, easeIn, lerp, prog } from '../../kit/motion';
import { IsoCity, roofOf } from '../art/IsoCity';
import { Embers } from '../fx/Overlays';
import { backOut, burst, RgbTxt, Rise, Slam, Txt } from '../fx/Type';
import { F, HEAT, K, useBox } from '../theme';
import { CUE, CUT, FEATURES } from '../timing';

const START = CUT.build + 0.1;
/** Which roof each feature stands on (grid column, row), in the order they pop. */
const ROOFS: [number, number][] = [[2, 2], [4, 1], [1, 4], [0, 2], [5, 3], [3, 5]];
/** How far above its roof each label stands, so neighbours never touch. */
const LIFT = [72, 78, 84, 112, 70, 78];
const pinAt = (k: number) => CUE.cityLit + k * 0.25;

const Pin: React.FC<{ t: number; at: number; label: string; i: number; j: number; tone: string; lift: number }> = ({ t, at, label, i, j, tone, lift }) => {
  if (t < at) return null;
  const [x, y] = roofOf(i, j), pop = backOut(prog(t, at, at + 0.22), 2.2), w = label.length * 15.5 + 46;
  return (
    <g>
      <line x1={x} y1={y} x2={x} y2={y - lift * pop} stroke={tone} strokeWidth={3} opacity={0.85} />
      <circle cx={x} cy={y} r={5 + 26 * prog(t, at, at + 0.4)} fill="none" stroke={tone} strokeWidth={3} opacity={1 - prog(t, at, at + 0.4)} />
      <circle cx={x} cy={y} r={5} fill={tone} />
      <g transform={`translate(${x} ${y - lift - 26}) scale(${pop * 1.22})`}>
        <rect x={-w / 2} y={-22} width={w} height={44} rx={9} fill="#0b0a12" opacity={0.94} stroke={tone} strokeWidth={2.5} />
        <rect x={-w / 2 + 14} y={-6} width={12} height={12} rx={3} fill={tone} transform={`rotate(45 ${-w / 2 + 20} 0)`} />
        <text x={12} y={9} textAnchor="middle" fontFamily={F.head} fontWeight={600} fontSize={27} letterSpacing={3.4} fill="#ffffff">{label}</text>
      </g>
    </g>
  );
};

/** A block of copy that holds from `from` to `to` and leaves upward in its last tenth of a second. */
const Card: React.FC<{ t: number; from: number; to: number; align: string; children: ReactNode }> = ({ t, from, to, align, children }) => {
  if (t < from || t >= to) return null;
  const e = easeIn(prog(t, to - 0.1, to));
  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: align, transform: `translateY(${-46 * e}px)`, opacity: 1 - e, filter: e > 0.02 ? `blur(${(e * 10).toFixed(1)}px)` : undefined }}>
      {children}
    </div>
  );
};

export const Build: React.FC<{ t: number }> = ({ t }) => {
  const { W, H, portrait, safe } = useBox();
  const city = portrait ? { x: 540, y: 1222, s: 1 } : { x: 1392, y: 668, s: 0.78 };
  const col = portrait ? { x: safe.x + 15, w: safe.w - 30, top: 336, align: 'center' } : { x: 290, w: 640, top: 290, align: 'flex-start' };
  const origin = portrait ? '50% 50%' : '0% 50%';
  const lit = prog(t, CUE.cityLit, CUE.cityLit + 0.6);
  const dive = easeIn(prog(t, CUT.product - 0.24, CUT.product));
  const push = 1 + 0.07 * ease(prog(t, CUT.build, CUT.product)) + 0.035 * bump(t, CUE.cityLit, 7) + 0.9 * dive;
  const small = { size: portrait ? 100 : 84, weight: 700, tracking: 0.08, color: '#ffffff' };
  const big = portrait ? 236 : 190;
  return (
    <AbsoluteFill style={{ background: K.bg }}>
      {/* drawing paper, then the city's own light */}
      <AbsoluteFill style={{ opacity: lerp(0.5, 0.16, lit), backgroundImage: `linear-gradient(rgba(249,115,22,0.16) 2px, transparent 2px), linear-gradient(90deg, rgba(249,115,22,0.16) 2px, transparent 2px)`,
        backgroundSize: '90px 90px', backgroundPosition: `${(t * 14) % 90}px ${(t * 14) % 90}px`, maskImage: `radial-gradient(ellipse at ${city.x}px ${city.y}px, #000 0%, transparent 70%)`,
        WebkitMaskImage: `radial-gradient(ellipse at ${city.x}px ${city.y}px, #000 0%, transparent 70%)` }} />
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 62% 36% at ${city.x}px ${city.y - 60}px, rgba(239,68,68,${lerp(0.16, 0.5, lit)}) 0%, rgba(249,115,22,${lerp(0.05, 0.2, lit)}) 45%, rgba(7,7,11,0) 100%)` }} />
      <Embers t={t} n={46} amount={lit} seed="build" />

      <svg width={W} height={H} style={{ position: 'absolute', inset: 0, filter: dive > 0.02 ? `blur(${(dive * 14).toFixed(1)}px)` : undefined }}>
        <g transform={`translate(${city.x} ${city.y}) scale(${city.s * push})`}>
          <IsoCity t={t} from={START} lit={CUE.cityLit} />
          {FEATURES.map((label, k) => (
            <Pin key={label} t={t} at={pinAt(k)} label={label} i={ROOFS[k][0]} j={ROOFS[k][1]} tone={k % 2 === 0 ? K.orange : K.amber} lift={LIFT[k]} />
          ))}
        </g>
      </svg>
      <AbsoluteFill style={{ background: portrait ? 'linear-gradient(to bottom, rgba(7,7,11,0.9) 0%, rgba(7,7,11,0.75) 30%, rgba(7,7,11,0) 46%)' : 'linear-gradient(to right, rgba(7,7,11,0.85) 0%, rgba(7,7,11,0.6) 40%, rgba(7,7,11,0) 58%)' }} />

      <div style={{ position: 'absolute', left: col.x, width: col.w, top: col.top, opacity: 1 - dive }}>
        <Card t={t} from={CUT.build} to={CUE.build} align={col.align}>
          <Rise t={t} at={CUT.build + 0.06}><Txt text="now is the" width={col.w} face={small} /></Rise>
          <Slam t={t} at={CUE.perfect} from={2} dur={0.16} origin={origin}>
            <RgbTxt text="PERFECT TIME" width={col.w} split={22 * burst(t, CUE.perfect, 0.22)} face={{ size: big, fill: HEAT, glow: '0 0 54px rgba(249,115,22,0.6)' }} />
          </Slam>
        </Card>
        <Card t={t} from={CUE.build} to={CUE.create} align={col.align}>
          <Rise t={t} at={CUE.build}><Txt text="to build your own" width={col.w} face={small} /></Rise>
          <Slam t={t} at={CUE.server} from={2} dur={0.16} origin={origin}>
            <RgbTxt text="RP SERVER." width={col.w} split={22 * burst(t, CUE.server, 0.22)} face={{ size: big, fill: HEAT, glow: '0 0 54px rgba(249,115,22,0.6)' }} />
          </Slam>
        </Card>
        <Card t={t} from={CUE.create} to={CUT.product + 1} align={col.align}>
          <Rise t={t} at={CUE.create}><Txt text="create a" width={col.w} face={small} /></Rise>
          <Slam t={t} at={CUE.like} from={2} dur={0.16} origin={origin}>
            <RgbTxt text="GTA 6-LIKE" width={col.w} split={22 * burst(t, CUE.like, 0.22)} face={{ size: big, color: '#ffffff' }} />
          </Slam>
          <Slam t={t} at={CUE.experience} from={2} dur={0.16} origin={origin}>
            <RgbTxt text="EXPERIENCE." width={col.w} split={22 * burst(t, CUE.experience, 0.22)} face={{ size: big, fill: HEAT, glow: '0 0 54px rgba(249,115,22,0.6)' }} />
          </Slam>
        </Card>
      </div>

      <AbsoluteFill style={{ background: `radial-gradient(ellipse 70% 42% at ${city.x}px ${city.y - 80}px, rgba(255,214,150,0.85) 0%, rgba(249,115,22,0.35) 40%, rgba(7,7,11,0) 80%)`,
        opacity: bump(t, CUE.cityLit, 9), mixBlendMode: 'screen' }} />
    </AbsoluteFill>
  );
};
