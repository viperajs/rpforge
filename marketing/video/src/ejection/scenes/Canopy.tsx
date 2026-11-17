/**
 * Scenes 3 and 4a — the cockpit from the side, one set.
 *
 *  3  ("The canopy blows off.")  On "blows" a flash runs along the canopy's
 *     rail, smoke bursts out and the canopy flies up and back, tumbling; the
 *     wind streaks thicken.
 *  4a ("A rocket under the seat fires,")  The seat creeps up its rails, then
 *     on "fires" the rocket under it lights and throws it out of the top of
 *     the frame on a column of flame and smoke.
 *
 * Stage units: the fuselage's sill at y=-40, the seat pan at (0, 104).
 */
import { random } from 'remotion';
import { useLayout } from '../../kit/layout';
import { bump, clamp, ease, easeIn, lerp, prog } from '../../kit/motion';
import { Gradient, Stage } from '../../kit/Stage';
import { PilotDefs, RocketFlame, SidePilot, SideSeat } from '../art/Pilot';
import { SkyDefs, SmokeTrail } from '../art/Sky';
import { CUE, CUT } from '../timing';

const SEAT = [0, 104] as const;
const CANOPY = 'M -200 -40 C -176 -224 -40 -276 80 -276 C 200 -276 284 -196 318 -40 Z';

/** How far the seat has risen at time t (stage units, upward positive). */
export function seatRise(t: number) {
  const creep = 46 * ease(prog(t, CUT.rocket + 0.25, CUE.ignite));
  const u = Math.max(0, t - CUE.ignite);
  return creep + 420 * u + 3200 * u * u;
}
const nozzleAt = (te: number): [number, number] => [SEAT[0] - 4, SEAT[1] + 90 - seatRise(te)];

/** Wind streaks rushing past (right to left): `n` thin lines in a band. */
const Wind: React.FC<{ t: number; n: number; opacity: number; xr: number }> = ({ t, n, opacity, xr }) => {
  const tile = xr * 2 + 800, out = [];
  for (let i = 0; i < n; i++) {
    const r = (k: string) => random(`wind-${i}-${k}`);
    const x = ((((r('x') * tile - t * (1800 + 1400 * r('v'))) % tile) + tile) % tile) - tile / 2;
    out.push(<rect key={i} x={x} y={-760 + 1500 * r('y')} width={120 + 260 * r('w')} height={3 + 3 * r('h')} rx={3} fill="#ffffff" opacity={opacity * (0.3 + 0.7 * r('o'))} />);
  }
  return <g>{out}</g>;
};

export const Canopy: React.FC<{ t: number }> = ({ t }) => {
  const L = useLayout();
  const launch = t >= CUT.rocket;
  const u = Math.max(0, t - CUE.bang), gone = t >= CUE.bang;
  const flash = bump(t, CUE.bang, 9);
  const boom = Math.max(flash, bump(t, CUE.ignite, 7));
  const shake: [number, number] = [12 * boom * Math.sin(t * 97), 10 * boom * Math.cos(t * 89)];
  const rise = seatRise(t), power = clamp((t - CUE.ignite) / 0.08) * (1 - 0.25 * prog(t, CUE.ignite + 0.4, CUE.ignite + 1.2));
  const cam = launch
    ? { zoom: lerp(1.66, 1.76, ease(prog(t, CUT.rocket, CUE.ignite))), fy: -110 - 360 * easeIn(prog(t, CUE.ignite, CUE.ignite + 0.5)), at: [0.5, L.portrait ? 0.5 : 0.52] as [number, number] }
    : { zoom: lerp(1.55, 1.64, ease(prog(t, CUT.canopy, CUT.rocket))), fy: -150, at: [0.5, L.portrait ? 0.45 : 0.47] as [number, number] };
  const xr = L.portrait ? 700 : 1500;
  return (
    <Stage zoom={cam.zoom} fx={launch ? 0 : 60} fy={cam.fy} at={cam.at} shake={shake}
      bg={<Gradient id="cn-bg" stops={[[0, '#26305a'], [0.55, '#5a4b72'], [1, '#b06a52']]} />}>
      <SkyDefs id="cn" tint="#c8bfd0" />
      <PilotDefs id="cn" />
      <defs>
        <linearGradient id="cn-body" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#5f6b7d" /><stop offset="0.35" stopColor="#323b4b" /><stop offset="1" stopColor="#151a23" />
        </linearGradient>
        <linearGradient id="cn-glass" x1="0" y1="0" x2="0.3" y2="1">
          <stop offset="0" stopColor="#9fb8d4" stopOpacity={0.55} /><stop offset="1" stopColor="#2a3a4e" stopOpacity={0.5} />
        </linearGradient>
        <radialGradient id="cn-flash"><stop offset="0" stopColor="#fff6d6" /><stop offset="1" stopColor="#ffb347" stopOpacity={0} /></radialGradient>
      </defs>
      <Wind t={t} n={gone ? 26 : 12} opacity={gone ? 0.35 : 0.18} xr={xr} />
      {/* the seat and pilot, then the fuselage in front of their lower half */}
      <g transform={`translate(${SEAT[0]} ${SEAT[1] - rise})`}>
        <SideSeat id="cn" />
        <SidePilot id="cn" />
      </g>
      <path d="M -1600 -52 L -330 -46 C -300 -44 -280 -42 -260 -40 L 420 -40 C 700 -30 980 30 1250 150 C 980 250 700 320 420 330 L -1600 330 Z" fill="url(#cn-body)" />
      <path d="M -1600 -52 L -330 -46 L 420 -40 C 700 -30 980 30 1250 150 L 1236 154 C 970 38 700 -22 420 -32 L -330 -38 L -1600 -44 Z" fill="#a3afc0" opacity={0.4} />
      <rect x={-220} y={-48} width={560} height={12} rx={6} fill="#262d38" />
      {/* panel seams and rivets on the fuselage */}
      {[-900, -520, 520, 860].map(x => <rect key={x} x={x} y={-30} width={5} height={330} fill="#0f131a" opacity={0.5} />)}
      {Array.from({ length: 24 }, (_, k) => <circle key={k} cx={-1100 + k * 95} cy={22} r={4} fill="#8a96a8" opacity={0.3} />)}
      <rect x={-1600} y={120} width={2850} height={10} fill="#0f131a" opacity={0.35} />
      {/* the rocket's fire and smoke, over the fuselage it bursts out of */}
      <SmokeTrail id="cn" t={t} from={CUE.ignite} until={CUE.ignite + 0.8} every={0.035} life={1.1} source={nozzleAt} drift={[-420, 260]} r0={22} r1={110} opacity={0.75} seed="rocket" />
      <g transform={`translate(${SEAT[0]} ${SEAT[1] - rise})`}><RocketFlame id="cn" t={t} power={power} /></g>
      {/* the canopy: on its rail until "blows", then up and away */}
      {(!gone || u < 1.2) && (
        <g transform={`translate(${-560 * u - 700 * u * u} ${-1250 * u + 420 * u * u}) rotate(${-150 * u} 60 -160)`}>
          <path d={CANOPY} fill="url(#cn-glass)" />
          <path d="M -150 -150 C -110 -230 -20 -256 70 -256 L 64 -240 C -20 -240 -96 -218 -132 -146 Z" fill="#ffffff" opacity={0.3} />
          <path d="M -200 -40 C -198 -56 -194 -70 -190 -80 L 312 -80 C 315 -66 317 -54 318 -40 Z" fill="#2c3440" />
        </g>
      )}
      {/* the bang: a flash along the rail, smoke bursting out */}
      {flash > 0.01 && (
        <g>
          <ellipse cx={60} cy={-44} rx={360} ry={70} fill="url(#cn-flash)" opacity={flash} />
          <rect x={-210} y={-54} width={540} height={10} rx={5} fill="#fff3c4" opacity={flash} />
        </g>
      )}
      <SmokeTrail id="cn" t={t} from={CUE.bang} until={CUE.bang + 0.3} every={0.012} life={0.9} seed="rail"
        source={te => [-200 + 520 * random(`rail-${Math.round(te * 1000)}`), -44]} drift={[-520, -160]} r0={16} r1={70} opacity={0.7} />
      {/* shards from the canopy's frame */}
      {gone && u < 0.8 && Array.from({ length: 10 }, (_, k) => {
        const r = (q: string) => random(`shard-${k}-${q}`);
        const vx = -300 - 900 * r('x'), vy = -500 - 700 * r('y');
        return <rect key={k} x={-200 + 500 * r('p') + vx * u} y={-50 + vy * u + 900 * u * u} width={14} height={6} rx={2} fill="#1b2029"
          transform={`rotate(${720 * u * (r('r') - 0.5)} ${-200 + 500 * r('p') + vx * u} ${-50 + vy * u + 900 * u * u})`} opacity={1 - u} />;
      })}
      <Wind t={t + 7.3} n={gone ? 10 : 4} opacity={gone ? 0.45 : 0.2} xr={xr} />
    </Stage>
  );
};
