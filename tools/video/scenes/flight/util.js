// Pure helpers for the flight film. Every function here depends only on its
// arguments — frames.js renders each frame as a function of t, so nothing may
// read a clock or Math.random.
import * as THREE from 'three';

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, p) => a + (b - a) * p;
export const prog = (t, a, b) => clamp((t - a) / (b - a));
export const smooth = p => p * p * (3 - 2 * p);
export const smoother = p => p * p * p * (p * (p * 6 - 15) + 10);
export const easeInOut = p => (p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);
export const easeOut = p => 1 - Math.pow(1 - p, 3);
export const easeIn = p => p * p * p;

export const hash = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
// Value noise in [-1, 1], smooth in t.
export const noise1 = (t, seed = 0) => {
  const i = Math.floor(t), f = t - i, u = f * f * (3 - 2 * f);
  return lerp(hash(i + seed * 57.3), hash(i + 1 + seed * 57.3), u) * 2 - 1;
};
// A few octaves: camera operators and turbulence are not a single sine.
export const fbm1 = (t, seed = 0, oct = 3) => {
  let s = 0, a = .5, f = 1, n = 0;
  for (let o = 0; o < oct; o++) { s += a * noise1(t * f, seed + o * 13.1); n += a; a *= .5; f *= 2.13; }
  return s / n;
};

// Monotone cubic interpolation (Fritsch–Carlson) through [x, y] pairs: smooth
// body profiles without the overshoot a plain spline adds between close points.
export function profile(pts) {
  const n = pts.length, xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  const d = [], m = new Array(n);
  for (let i = 0; i < n - 1; i++) d.push((ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]));
  m[0] = d[0]; m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (d[i] === 0) { m[i] = m[i + 1] = 0; continue; }
    const a = m[i] / d[i], b = m[i + 1] / d[i], s = a * a + b * b;
    if (s > 9) { const k = 3 / Math.sqrt(s); m[i] = k * a * d[i]; m[i + 1] = k * b * d[i]; }
  }
  return x => {
    if (x <= xs[0]) return ys[0];
    if (x >= xs[n - 1]) return ys[n - 1];
    let i = 0; while (x > xs[i + 1]) i++;
    const h = xs[i + 1] - xs[i], t = (x - xs[i]) / h, t2 = t * t, t3 = t2 * t;
    return (2 * t3 - 3 * t2 + 1) * ys[i] + (t3 - 2 * t2 + t) * h * m[i] +
      (-2 * t3 + 3 * t2) * ys[i + 1] + (t3 - t2) * h * m[i + 1];
  };
}

// A timed path: keys [t, x, y, z]. Centripetal Catmull–Rom in space, with time
// mapped through the keys, so velocity is continuous across keys.
export function timedPath(keys) {
  const pts = keys.map(k => new THREE.Vector3(k[1], k[2], k[3]));
  const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal');
  const ts = keys.map(k => k[0]);
  const tp = profile(ts.map((t, i) => [t, i / (ts.length - 1)]));
  const out = new THREE.Vector3();
  const at = t => curve.getPoint(clamp(tp(t)), out.clone());
  return { at, t0: ts[0], t1: ts[ts.length - 1] };
}

// Flight attitude from physics. A craft that holds itself up with thrust has
// its thrust axis along a − g plus drag: it tilts into every acceleration and
// leans forward against the air at speed — the same rule a quadcopter obeys.
// Returns the thrust direction and the velocity, by central differences.
export function flightState(pos, t, { dt = 1 / 120, drag = .0009 } = {}) {
  const p0 = pos(t - dt), p1 = pos(t), p2 = pos(t + dt);
  const v = p2.clone().sub(p0).multiplyScalar(1 / (2 * dt));
  const a = p2.clone().add(p0).sub(p1.clone().multiplyScalar(2)).multiplyScalar(1 / (dt * dt));
  // Thrust per unit mass = a − g + (drag/m)·|v|v.
  const thrust = a.clone().add(new THREE.Vector3(0, 9.81, 0)).addScaledVector(v, drag * v.length());
  return { p: p1, v, a, thrust };
}

// Build the craft's world matrix. Heading follows the horizontal velocity
// (or `yawHint` when hovering); `bodyShare` is how much of the thrust tilt the
// body takes — the rest goes to the tilting ducts. Roll is always the body's.
export function attitude(state, { yawHint = null, bodyShare = .35, minSpeed = 4 } = {}) {
  const { p, v, thrust } = state;
  const hv = new THREE.Vector3(v.x, 0, v.z);
  const hs = hv.length();
  let fwd;
  if (yawHint) {
    const w = clamp((hs - minSpeed * .5) / minSpeed);
    fwd = yawHint.clone().setY(0).normalize().lerp(hs > 1e-4 ? hv.clone().normalize() : yawHint.clone().setY(0).normalize(), w).normalize();
  } else fwd = hs > 1e-4 ? hv.normalize() : new THREE.Vector3(1, 0, 0);
  const up = thrust.clone().normalize();
  // Split the tilt: the forward component of the tilt (pitch) is shared with
  // the ducts, the lateral one (roll, banking) stays on the body.
  const right = new THREE.Vector3().crossVectors(fwd, new THREE.Vector3(0, 1, 0)).normalize();
  const pitchComp = up.dot(fwd), rollComp = up.dot(right);
  const bodyUp = new THREE.Vector3(0, 1, 0)
    .addScaledVector(fwd, pitchComp * bodyShare / Math.max(up.y, .2))
    .addScaledVector(right, rollComp / Math.max(up.y, .2)).normalize();
  const bodyFwd = fwd.clone().sub(bodyUp.clone().multiplyScalar(fwd.dot(bodyUp))).normalize();
  const bodyRight = new THREE.Vector3().crossVectors(bodyFwd, bodyUp).normalize();
  const m = new THREE.Matrix4().makeBasis(bodyFwd, bodyUp, bodyRight).setPosition(p);
  const ductTilt = Math.atan2(pitchComp, up.y) * (1 - bodyShare);
  return { matrix: m, ductTilt, speed: v.length(), thrust: thrust.length() };
}

// Critically damped spring, integrated at a fixed step from `t0`, so a
// follow-camera lags its target like an operator does. Memoised per shot.
// The spring also matches the target's velocity, so a steady pass leaves no
// lag — only changes of speed or direction do, as with a real operator.
export function springFollow(target, t0, t1, { omega = 4, step = 1 / 240 } = {}) {
  const n = Math.ceil((t1 - t0) / step) + 2;
  const xs = new Float32Array(n * 3);
  const p = target(t0).clone();
  const v = target(t0 + step).sub(target(t0)).multiplyScalar(1 / step);
  for (let i = 0; i < n; i++) {
    const t = t0 + i * step, g = target(t), gv = target(t + step).sub(target(t - step)).multiplyScalar(.5 / step);
    // x'' = ω²(g − x) + 2ω(g' − x')
    const acc = g.clone().sub(p).multiplyScalar(omega * omega).addScaledVector(gv.sub(v), 2 * omega);
    v.addScaledVector(acc, step); p.addScaledVector(v, step);
    xs[i * 3] = p.x; xs[i * 3 + 1] = p.y; xs[i * 3 + 2] = p.z;
  }
  return t => {
    const f = clamp((t - t0) / step, 0, n - 1.001), i = Math.floor(f), u = f - i;
    return new THREE.Vector3(lerp(xs[i * 3], xs[i * 3 + 3], u), lerp(xs[i * 3 + 1], xs[i * 3 + 4], u), lerp(xs[i * 3 + 2], xs[i * 3 + 5], u));
  };
}

// Quasi-random sequences for the sub-frame samples (time, aperture, pixel).
export const r2 = (i, s = 0) => {
  const g = 1.32471795724474602596, a1 = 1 / g, a2 = 1 / (g * g);
  return [((.5 + a1 * (i + s)) % 1), ((.5 + a2 * (i + s)) % 1)];
};
