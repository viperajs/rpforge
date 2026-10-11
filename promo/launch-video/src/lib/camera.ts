import {noise2D} from '@remotion/noise';
import {VIDEO} from '../brand';
import {EASE, type Ease, progress} from './motion';

/**
 * A 2.5D camera. Every scene is a flat plane laid out in frame pixels and
 * placed somewhere in one 3D world; the camera flies between them. Planes are
 * projected with plain 2D translate+scale (no CSS 3D), so Chrome paints text
 * crisp at whatever size it lands — and planes at different depths move at
 * different speeds, which is what makes it read as one continuous camera.
 */
export type Vec3 = {x: number; y: number; z: number};
export type Cam = Vec3 & {roll: number};

export const FOCAL = 1000;
export const ANCHOR = {x: VIDEO.width / 2, y: VIDEO.height / 2};

// The camera never stops: a slow push forward under everything else (px/frame).
export const PUSH = 0.7;

export type CamKey = {
  from: number;
  to: number;
  target: Partial<Cam>;
  ease?: Ease;
};
type CamMove = {from: number; to: number; delta: Partial<Cam>; ease: Ease};

const AXES = ['x', 'y', 'z', 'roll'] as const;

/** Absolute keys → summed deltas, so overlapping moves blend instead of fight. */
export const buildMoves = (start: Cam, keys: CamKey[]): CamMove[] => {
  const cur: Cam = {...start};
  return keys.map((k) => {
    const delta: Partial<Cam> = {};
    for (const a of AXES) {
      const t = k.target[a];
      if (t === undefined) continue;
      delta[a] = t - cur[a];
      cur[a] = t;
    }
    return {from: k.from, to: k.to, delta, ease: k.ease ?? EASE.move};
  });
};

export const evalCamera = (frame: number, start: Cam, moves: CamMove[]): Cam => {
  const cam: Cam = {...start};
  for (const m of moves) {
    const p = m.ease(progress(frame, m.from, m.to));
    for (const a of AXES) cam[a] += (m.delta[a] ?? 0) * p;
  }
  cam.z += PUSH * frame;
  // Hand-held float: a few px and a fraction of a degree, low frequency.
  cam.x += 5 * noise2D('cam-x', frame / 85, 0);
  cam.y += 5 * noise2D('cam-y', frame / 85, 0);
  cam.roll += 0.16 * noise2D('cam-r', frame / 120, 0);
  return cam;
};

/**
 * Where to put the camera so that, at `frame`, plane-local point (u, v) sits
 * at screen point (sx, sy) at `zoom`× — compensating for the constant push.
 */
export const aim = (
  plane: Vec3,
  frame: number,
  {u = ANCHOR.x, v = ANCHOR.y, sx = ANCHOR.x, sy = ANCHOR.y, zoom = 1, roll = 0} = {},
): Cam => ({
  x: plane.x + (u - ANCHOR.x) - (sx - ANCHOR.x) / zoom,
  y: plane.y + (v - ANCHOR.y) - (sy - ANCHOR.y) / zoom,
  z: plane.z - FOCAL / zoom - PUSH * frame,
  roll,
});

export type Projection = {d: number; s: number; dx: number; dy: number};

export const projectPlane = (plane: Vec3, cam: Cam): Projection => {
  const d = plane.z - cam.z;
  const s = FOCAL / d;
  return {d, s, dx: (plane.x - cam.x) * s, dy: (plane.y - cam.y) * s};
};

/** Screen position of plane-local point (u, v), before the camera roll. */
export const toScreen = (plane: Vec3, cam: Cam, u: number, v: number) => {
  const {s, dx, dy} = projectPlane(plane, cam);
  return {x: ANCHOR.x + dx + (u - ANCHOR.x) * s, y: ANCHOR.y + dy + (v - ANCHOR.y) * s, s};
};
