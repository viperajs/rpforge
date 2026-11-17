/**
 * Scene 5 — the descent ("A small chute steadies the fall, the seat drops
 * away, and the main parachute opens..."). The seat and pilot tumble down
 * past rising clouds. On "chute" a small chute pops out above them and on
 * "steadies" the tumbling dies away. On "drops" the seat falls away and the
 * legs hang free. On "main" a streamer pulls out, and on "opens" the canopy
 * blooms; the pilot swings under it and drifts down. Then the dark comes
 * down from the top of the frame (`wipeMask`, used by Short) to the brand.
 */
import { random } from 'remotion';
import { useLayout } from '../../kit/layout';
import { bump, clamp, ease, easeIn, easeOut, lerp, prog, spring } from '../../kit/motion';
import { Gradient, Stage } from '../../kit/Stage';
import { Drogue, MainChute, Streamer } from '../art/Chute';
import { PilotDefs, SIDE_SHOULDER, SidePilot, SideSeat } from '../art/Pilot';
import { CloudField, SkyDefs } from '../art/Sky';
import { CUE, CUT } from '../timing';

/** The wipe: from just before "straight" until the brand's background is all that is left. */
export const WIPE = { from: CUT.brand - 0.08, to: CUT.brand + 0.42 };
/** The dark coming down: the descent stays visible below a soft edge that moves from above the frame to below it. */
export function wipeMask(t: number, H: number) {
  const e = lerp(-260, H + 40, ease(prog(t, WIPE.from, WIPE.to)));
  return `linear-gradient(to bottom, transparent 0px, transparent ${e.toFixed(1)}px, black ${(e + 220).toFixed(1)}px)`;
}

/** How fast the camera falls with them: fast in the tumble, slower under the small chute, slow under the main. */
const fallSpeed = (s: number) => 1100 - 500 * ease(prog(s, CUE.steady - 0.1, CUE.steady + 0.6)) - 420 * ease(prog(s, CUE.mainOpen, CUE.mainOpen + 0.5));
function fallen(t: number) {
  let d = 0;
  for (let s = CUT.descent; s < t; s += 1 / 240) d += fallSpeed(s) / 240;
  return d;
}

/** Air streaks rising past while they fall fast. */
const Streaks: React.FC<{ t: number; d: number; xr: number; opacity: number }> = ({ t, d, xr, opacity }) => {
  if (opacity <= 0.01) return null;
  const tile = 2400, out = [];
  for (let i = 0; i < 18; i++) {
    const r = (k: string) => random(`st-${i}-${k}`);
    const y = ((((r('y') * tile - d * (1.4 + r('v'))) % tile) + tile) % tile) - tile / 2;
    out.push(<rect key={i} x={(r('x') * 2 - 1) * xr} y={y} width={3 + 2 * r('w')} height={140 + 220 * r('h')} rx={3} fill="#ffffff" opacity={opacity * (0.3 + 0.7 * r('o'))} />);
  }
  return <g>{out}</g>;
};

export const Descent: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const d = fallen(t), xr = L.portrait ? 700 : 1500;
  // tumbling until the small chute steadies them, then a slow sway; a pendulum under the main
  const settle = ease(prog(t, CUE.steady - 0.1, CUE.steady + 0.7));
  const tumble = (1 - settle) * 34 * Math.sin((t - CUT.descent) * 4.6) + 4 * Math.sin(t * 1.7) * settle;
  const swingT = t - CUE.mainOpen, swing = swingT > 0 ? 9 * Math.sin(swingT * 3.2) * Math.exp(-swingT * 0.7) : 0;
  const drogueOpen = spring(t, CUE.drogue, 0.4) * (t >= CUE.drogue ? 1 : 0);
  // the seat leaves on "drops"
  const away = Math.max(0, t - CUE.seatAway), seatGone = away > 1.6;
  const legs = ease(prog(t, CUE.seatAway + 0.05, CUE.seatAway + 0.7)), arms = ease(prog(t, CUE.mainOpen - 0.1, CUE.mainOpen + 0.5));
  // the main: a streamer from "main", the canopy blooming on "opens"
  const streamer = easeOut(prog(t, CUE.mainOut, CUE.mainOpen)) * 470;
  const mainOpen = t >= CUE.mainOpen ? spring(t, CUE.mainOpen, 0.6) : 0;
  const drogueFade = 1 - prog(t, CUE.mainOpen, CUE.mainOpen + 0.35);
  const rot = tumble + swing;
  // the camera pulls back to take in the canopy
  const wide = ease(prog(t, CUE.mainOut - 0.1, CUE.mainOpen + 0.45));
  const zoom = lerp(1.0, 0.6, wide), fy = lerp(-90, -360, wide), aty = lerp(L.portrait ? 0.48 : 0.5, 0.45, wide);
  const snap = Math.max(bump(t, CUE.drogue, 10), bump(t, CUE.mainOpen, 7));
  const shake: [number, number] = [5 * snap * Math.sin(t * 90), 7 * snap * Math.cos(t * 80)];
  const anchor = [SIDE_SHOULDER[0] - 26, SIDE_SHOULDER[1] - 100] as const;   // the chute pack behind the shoulders
  return (
    <Stage zoom={zoom} fx={0} fy={fy} at={[0.5, aty]} shake={shake}
      bg={<Gradient id="ds-bg" stops={[[0, '#33406f'], [0.5, '#7f6b92'], [1, '#e2a07a']]} />}>
      <SkyDefs id="ds" tint="#d6c3cf" />
      <PilotDefs id="ds" />
      <CloudField id="ds" seed="ds-far" n={8} travel={d * 0.5} xr={xr * 1.4} s0={0.6} s1={1.1} opacity={0.4} tile={3600} />
      <Streaks t={t} d={d} xr={xr} opacity={0.35 * (1 - settle * 0.7) * (1 - wide)} />
      {/* rotate the whole rig: about the pilot while tumbling, about the canopy once it holds them */}
      <g transform={`rotate(${rot} 0 ${lerp(-120, -900, wide)})`}>
        {/* the seat, falling away once it lets go */}
        {!seatGone && (
          <g transform={`translate(${-60 * away} ${180 * away + 1400 * away * away}) rotate(${70 * away} 0 -150)`} opacity={1 - prog(away, 1.1, 1.6)}>
            <SideSeat id="ds" />
          </g>
        )}
        {/* the small chute, then the streamer and the main */}
        {drogueOpen > 0 && (
          <g transform={`translate(${anchor[0]} ${anchor[1] - streamer})`} opacity={drogueFade}>
            <Drogue id="ds-dr" open={drogueOpen} sway={-tumble * 0.6} />
          </g>
        )}
        <g transform={`translate(${anchor[0]} ${anchor[1]})`}><Streamer len={mainOpen > 0 ? 0 : streamer} t={t} /></g>
        {mainOpen > 0 && <g transform={`translate(${SIDE_SHOULDER[0]} ${SIDE_SHOULDER[1]})`}><MainChute id="ds-mn" open={mainOpen} /></g>}
        <SidePilot id="ds" legDrop={legs} arms={arms} />
      </g>
      <CloudField id="ds" seed="ds-near" n={4} travel={d * 1.2} xr={xr * 1.4} s0={1.0} s1={1.6} opacity={0.55} tile={4200} />
      {/* a flash of air as each chute snaps open */}
      <rect x={-2400} y={-3000} width={4800} height={6000} fill="#ffffff" opacity={0.07 * snap} />
    </Stage>
  );
};
