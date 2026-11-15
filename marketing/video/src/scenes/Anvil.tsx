/**
 * Scene 2 — the anvil, close. The hammer strikes on a steady beat (STRIKES:
 * both "hammered"s and "flat" land on it); each strike throws sparks, shakes
 * the frame a little and flattens the bar; on "folded" the bar's right half
 * swings up and over onto the left, and the next strikes flatten it again.
 * The chip counts the strikes.
 */
import { C } from '../brand';
import { CUT, FOLD, FOLD_AT, STRIKES, ws } from '../timing';
import { Chip } from '../ui/Chip';
import { bump, ease, easeIn, easeOut, heatColor, lerp, noise, prog, Sparks } from '../art/primitives';
import { Backdrop, Stage } from './Stage';

const TOP = 60; // the anvil's face
// The bar after each strike (width, height): flatter and longer with each one,
// half as long and twice as thick when folded, then flattened out again.
const START = { w: 420, h: 58 };
const PRE = FOLD_AT, POST = STRIKES.length - FOLD_AT;
const AFTER = STRIKES.map((_, i) => i < PRE
  ? { w: lerp(420, 600, (i + 1) / PRE), h: lerp(58, 30, (i + 1) / PRE) }
  : { w: lerp(300, 570, (i - PRE + 1) / POST), h: lerp(60, 25, (i - PRE + 1) / POST) });
const FOLDED = { w: 300, h: 60 };

function barAt(t: number) {
  let cur = START;
  for (let i = 0; i < STRIKES.length; i++) {
    const before = i === FOLD_AT ? FOLDED : cur, p = easeOut(prog(t, STRIKES[i], STRIKES[i] + 0.14));
    if (t < STRIKES[i]) return { ...cur, folding: i === FOLD_AT ? prog(t, FOLD.start, FOLD.end) : -1, i };
    cur = { w: lerp(before.w, AFTER[i].w, p), h: lerp(before.h, AFTER[i].h, p) };
  }
  return { ...cur, folding: -1, i: STRIKES.length };
}
const RAISED = 38;
function hammerAngle(t: number) {
  if (t < STRIKES[0] - 0.16) return RAISED + 6 * Math.sin((t - CUT.anvil) * 3);
  for (let i = 0; i < STRIKES.length; i++) {
    const s = STRIKES[i], next = STRIKES[i + 1] ?? CUT.diagram + 1;
    if (t < s) return lerp(RAISED, 0, easeIn(prog(t, s - 0.16, s)));
    if (t < next - 0.16) {
      if (t < s + 0.07) return lerp(0, 7, easeOut(prog(t, s, s + 0.07)));
      const high = i === FOLD_AT - 1 ? RAISED + 8 : RAISED; // lifts a little higher while the bar is folded
      return lerp(7, high, ease(prog(t, s + 0.07, Math.min(next - 0.16, s + 0.5))));
    }
  }
  return RAISED;
}

export const Anvil: React.FC<{ t: number }> = ({ t }) => {
  const bar = barAt(t), heat = 0.95 - 0.12 * prog(t, CUT.anvil, CUT.diagram);
  const orange = bump(t, ws(13), 3) * (t >= ws(13) ? 1 : 0);   // "glows orange" lands on the anvil
  const hit = STRIKES.reduce((a, s) => a + bump(t, s, 12), 0);
  const count = STRIKES.filter(s => t >= s).length;
  const shake: [number, number] = [9 * hit * noise(t * 40, 1), 9 * hit * noise(t * 40, 2)];
  const zoom = 1.02 + 0.07 * ease(prog(t, CUT.anvil, CUT.diagram)) + 0.03 * hit;
  const enter = easeOut(prog(t, CUT.anvil, CUT.anvil + 0.35));
  // the pivot sits where the head lands flat on the bar's top
  const nextH = bar.i < STRIKES.length ? (bar.i === FOLD_AT ? FOLDED.h : bar.h) : bar.h;
  const pivot = { x: 560, y: TOP - nextH - 70 - lerp(240, 0, enter) };
  const ang = hammerAngle(t);
  const hot = heatColor(heat), hotL = heatColor(heat, true);
  const half = bar.w / 2;
  return (
    <>
      <Stage zoom={zoom} fx={0} fy={-90} shake={shake} bg={<Backdrop id="anvil" top="#0b0809" bottom="#160d09" glow={{ x: 0.2, y: 0.45, r: 0.6, color: C.accent, a: 0.16 + 0.12 * hit }} />}>
        <defs>
          <linearGradient id="face" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#8a8f99" /><stop offset="1" stopColor="#4b4f58" /></linearGradient>
          <linearGradient id="iron" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor="#3a3d45" /><stop offset="0.5" stopColor="#4b4f58" /><stop offset="1" stopColor="#2c2e35" /></linearGradient>
          <linearGradient id="stump" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#4a2e1c" /><stop offset="1" stopColor="#241409" /></linearGradient>
          <radialGradient id="flash"><stop offset="0" stopColor="#fff3c4" stopOpacity={0.9} /><stop offset="0.4" stopColor="#ffb347" stopOpacity={0.35} /><stop offset="1" stopColor="#f97316" stopOpacity={0} /></radialGradient>
          <linearGradient id="sleeve" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor="#2a2e38" /><stop offset="0.55" stopColor="#1d2028" stopOpacity={0.7} /><stop offset="1" stopColor="#14161b" stopOpacity={0} /></linearGradient>
          <filter id="hotGlow" x="-50%" y="-300%" width="200%" height="700%"><feGaussianBlur stdDeviation="24" /></filter>
        </defs>
        <g transform="translate(0 -110)">
        {/* stump, base, waist, face, horn and heel */}
        <rect x={-260} y={380} width={520} height={600} rx={30} fill="url(#stump)" />
        <path d="M-300 400 L-230 300 L230 300 L300 400 Z" fill="url(#iron)" />
        <path d="M-210 300 L-120 130 L120 130 L210 300 Z" fill="url(#iron)" />
        <path d={`M-330 ${TOP} L-600 ${TOP + 30} Q-430 ${TOP + 70} -330 ${TOP + 74} Z`} fill="#5a5e68" />
        <rect x={300} y={TOP} width={120} height={56} rx={12} fill="#4b4f58" />
        <rect x={-340} y={TOP} width={660} height={76} rx={18} fill="url(#face)" />
        <rect x={-340} y={TOP} width={660} height={12} rx={6} fill="#a1a6b0" />
        {/* the bar: whole, or folding (the right half swings over the top) */}
        <rect x={-half - 20} y={TOP - bar.h - 30} width={bar.w + 40} height={bar.h + 60} rx={30} fill={C.accent} opacity={0.6 + 0.3 * hit + 0.35 * orange} filter="url(#hotGlow)" />
        {bar.folding < 0 ? (
          <g>
            <rect x={-half} y={TOP - bar.h} width={bar.w} height={bar.h} rx={Math.min(14, bar.h / 2)} fill={hot} />
            <rect x={-half} y={TOP - bar.h} width={bar.w} height={bar.h * 0.36} rx={Math.min(8, bar.h / 4)} fill={hotL} />
            {/* the fold's seam, welded shut by the next strike */}
            {bar.i === FOLD_AT + 1 && <rect x={-half} y={TOP - bar.h / 2 - 2} width={bar.w} height={4} fill="#c2410c" opacity={0.7 * (1 - prog(t, STRIKES[FOLD_AT], STRIKES[FOLD_AT] + 0.35))} />}
          </g>
        ) : (
          <g>
            <rect x={-half} y={TOP - bar.h} width={half} height={bar.h} rx={10} fill={hot} />
            <rect x={-half} y={TOP - bar.h} width={half} height={bar.h * 0.36} rx={6} fill={hotL} />
            <g transform={`rotate(${-180 * ease(bar.folding)} 0 ${TOP - bar.h})`}>
              <rect x={0} y={TOP - bar.h} width={half} height={bar.h} rx={10} fill={hot} />
              <rect x={0} y={TOP - bar.h} width={half} height={bar.h * 0.36} rx={6} fill={hotL} />
            </g>
          </g>
        )}
        {STRIKES.map((s, i) => <circle key={i} cx={0} cy={TOP - 40} r={260} fill="url(#flash)" opacity={bump(t, s, 9) * (t >= s ? 1 : 0)} />)}
        {STRIKES.map((s, i) => <Sparks key={i} t={t} t0={s} x={0} y={TOP - 30} n={34} seed={`strike${i}`} speed={1000} spread={Math.PI * 0.75} />)}
        {/* the hammer: head, handle, gloved hand and sleeve */}
        <g transform={`translate(${pivot.x} ${pivot.y}) rotate(${ang})`}>
          <rect x={-520} y={-17} width={560} height={34} rx={17} fill="#7a4a2a" />
          <rect x={-520} y={-17} width={560} height={12} rx={6} fill="#94603a" />
          <rect x={-630} y={-70} width={140} height={140} rx={20} fill="#3f434c" />
          <rect x={-630} y={-70} width={140} height={34} rx={14} fill="#5d626d" />
          <rect x={-640} y={40} width={160} height={30} rx={10} fill="#2c2f36" />
          <g transform={`rotate(${-ang * 0.5})`}>
            <rect x={30} y={-56} width={760} height={112} rx={50} fill="url(#sleeve)" />
          </g>
          <rect x={-40} y={-52} width={110} height={104} rx={40} fill="#3b2a20" />
        </g>
        </g>
      </Stage>
      <Chip label="STRIKES" show={easeOut(prog(t, CUT.anvil + 0.15, CUT.anvil + 0.5))} pulse={STRIKES.reduce((a, s) => a + bump(t, s, 7), 0)}>
        <span style={{ minWidth: 40, textAlign: 'center' }}>{count}</span>
      </Chip>
    </>
  );
};
