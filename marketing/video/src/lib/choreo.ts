// The mascot's choreography: a scene lists what it does and when (walk, jump,
// hammer blows, pointing, shrugs, waves) and pose() works out the frame.
import { compose, hop, point, restPose, shrug, swing, tap, wave, type Expression, type Pose } from '../components/Mascot';

export type Step =
  | { kind: 'walk'; f0: number; f1: number; x: number }
  /** A jump to (x, y); `scale` < 1 jumps "into" the screen (onto the UI), 1 back to the front floor. */
  | { kind: 'jump'; f0: number; f1: number; x: number; y: number; height?: number; scale?: number }
  | { kind: 'hit'; at: number; impact?: number }
  | { kind: 'tap'; at: number }
  | { kind: 'point'; f0: number; f1: number; angle?: number }
  | { kind: 'shrug'; f0: number; f1: number }
  | { kind: 'wave'; f0: number; f1: number }
  | { kind: 'hop'; at: number; height?: number }
  | { kind: 'face'; at: number; facing: 1 | -1 }
  | { kind: 'look'; f0: number; f1: number; look: number }
  | { kind: 'mood'; f0: number; f1: number; expression: Expression };

const smooth = (u: number) => u * u * (3 - 2 * u);
const c01 = (u: number) => Math.max(0, Math.min(1, u));

/** The pose on `frame` for a mascot that starts at (x, y), facing `facing`. */
export function pose(frame: number, start: { x: number; y: number; scale: number; facing: 1 | -1 }, steps: Step[]): Pose {
  let x = start.x, y = start.y, sc = start.scale;
  let facing = start.facing;
  let lift = 0, squash = 0;
  let walkPhase: number | undefined;
  const moves = steps.filter((s) => s.kind === 'walk' || s.kind === 'jump' || s.kind === 'face')
    .sort((a, b) => ('f0' in a ? a.f0 : a.at) - ('f0' in b ? b.f0 : b.at));
  for (const m of moves) {
    if (m.kind === 'face') { if (frame >= m.at) facing = m.facing; continue; }
    if (frame < m.f0) break;
    if (m.kind === 'walk') {
      if (frame >= m.f1) { x = m.x; continue; }
      const u = (frame - m.f0) / (m.f1 - m.f0);
      if (m.x !== x) facing = m.x > x ? 1 : -1;
      walkPhase = ((frame - m.f0) / 30) * 2.4;
      x = x + (m.x - x) * smooth(u);
      break;
    }
    // A jump: a parabola from where it stands to (x, y), squashing on take-off and landing.
    if (frame >= m.f1) {
      x = m.x; y = m.y; sc = m.scale ?? sc;
      const t = frame - m.f1;
      if (t < 8) squash = Math.max(squash, 0.13 * (1 - t / 8));
      continue;
    }
    const u = (frame - m.f0) / (m.f1 - m.f0);
    if (m.x !== x) facing = m.x > x ? 1 : -1;
    const h = m.height ?? 120;
    const k = smooth(u);
    const ny = y + (m.y - y) * k;
    x = x + (m.x - x) * k;
    sc = sc + ((m.scale ?? sc) - sc) * k;
    lift = h * 4 * u * (1 - u);
    y = ny;
    squash = -0.09 * Math.sin(Math.PI * u);
    break;
  }
  // The crouch before a take-off.
  for (const m of moves) {
    if (m.kind !== 'jump') continue;
    const t = m.f0 - frame;
    if (t > 0 && t <= 5) squash = Math.max(squash, 0.1 * (1 - (t - 1) / 5));
  }

  const base: Pose = { ...restPose(x, y, sc, facing), lift: lift * (sc / start.scale), squash, walk: walkPhase };
  const parts: Partial<Pose>[] = [];
  for (const s of steps) {
    switch (s.kind) {
      case 'hit': parts.push(swing(frame, s.at, s.impact)); break;
      case 'tap': parts.push(tap(frame, s.at)); break;
      case 'point': parts.push(point(frame, s.f0, s.f1, s.angle)); break;
      case 'shrug': parts.push(shrug(frame, s.f0, s.f1)); break;
      case 'wave': parts.push(wave(frame, s.f0, s.f1)); break;
      case 'hop': parts.push(hop(frame, s.at, s.height ?? 50)); break;
      case 'look': if (frame >= s.f0 && frame <= s.f1) parts.push({ look: s.look }); break;
      case 'mood': if (frame >= s.f0 && frame <= s.f1) parts.push({ expression: s.expression }); break;
      default: break;
    }
  }
  const out = compose(base, ...parts.filter((p) => Object.keys(p).length));
  // A hop adds to a jump's lift; squash from the jump wins while airborne.
  if (lift > 0) out.lift = lift + (parts.find((p) => p.lift)?.lift ?? 0);
  if (squash !== 0 && !parts.some((p) => p.squash)) out.squash = squash;
  return out;
}

/** Blend two poses (the hand-over between chapters), with a hop between them. */
export function blendPose(a: Pose, b: Pose, k: number): Pose {
  const u = smooth(c01(k));
  const lerp = (p: number, q: number) => p + (q - p) * u;
  return {
    ...b,
    x: lerp(a.x, b.x), y: lerp(a.y, b.y), scale: lerp(a.scale, b.scale),
    facing: u < 0.5 ? a.facing : b.facing,
    armR: lerp(a.armR, b.armR), armL: lerp(a.armL, b.armL), lean: lerp(a.lean, b.lean),
    squash: lerp(a.squash, b.squash) - 0.08 * Math.sin(Math.PI * u),
    headTilt: lerp(a.headTilt, b.headTilt), look: lerp(a.look, b.look),
    glow: lerp(a.glow, b.glow), lift: lerp(a.lift, b.lift) + 90 * Math.sin(Math.PI * u),
    walk: undefined,
  };
}
