// The shot list. Each shot maps a time to a camera, the craft's pose and
// state, and the film look. Times are seconds on the film's clock.
import * as THREE from 'three';
import { clamp, lerp, prog, smooth, smoother, easeInOut, easeOut, easeIn, fbm1, noise1, flightState, attitude, springFollow } from './util.js';
import { DUCTS } from './hull.js';
import { TRAIL_N } from './ocean.js';

export const FPS = 24;
const V = (x, y, z) => new THREE.Vector3(x, y, z);

// Hover dynamics for the lift-off: the flight controller drives height to a
// set-point through a slightly under-damped loop (it overshoots a little and
// settles), integrated at 1 kHz once, so every frame reads the same curve.
function liftCurve(tStart, target, { omega = 3.1, zeta = .62 } = {}) {
  const dt = 1 / 1000, n = 8000, ys = new Float32Array(n);
  let y = 0, v = 0;
  for (let i = 0; i < n; i++) {
    const t = i * dt;
    // Thrust ramps in over 0.35 s as the rotors reach lift speed.
    const auth = smooth(clamp(t / .35));
    const a = auth * (omega * omega * (target - y) - 2 * zeta * omega * v);
    v += a * dt; y += v * dt; if (y < 0) { y = 0; v = Math.max(0, v); }
    ys[i] = y;
  }
  return t => { const f = clamp((t - tStart) * 1000, 0, n - 2), i = Math.floor(f); return lerp(ys[i], ys[i + 1], f - i); };
}

function pose(car, pos, t, opts = {}) {
  const st = flightState(pos, t, opts);
  const att = attitude(st, opts);
  // Small turbulence: the air is never still under four ducted fans.
  const k = opts.turb ?? 1;
  const m = att.matrix;
  const r = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(
    fbm1(t * .9, 3) * .006 * k, fbm1(t * .7, 5) * .004 * k, fbm1(t * .8, 7) * .007 * k));
  m.multiply(r);
  car.group.matrixAutoUpdate = false;
  car.group.matrix.copy(m);
  car.group.matrix.decompose(car.group.position, car.group.quaternion, car.group.scale);
  car.group.updateMatrixWorld(true);
  return att;
}

// Handheld / operator noise on a look target.
const shake = (t, amp, seed = 0) => V(fbm1(t * 1.3, seed) * amp, fbm1(t * 1.1, seed + 9) * amp, fbm1(t * 1.2, seed + 17) * amp);

const lift = liftCurve(8.55, 1.45);
// Floor dust from the fans while the craft is near the floor (every studio
// shot calls this, so out-of-order renders never see stale particles).
const FANS_STATIC = DUCTS.map(([x, z]) => [x, z, 0, 0]);
const floorDust = (t, world) => world.dust.update(t, 8.45, 11.4, tt => V(0, lift(tt), 0), FANS_STATIC);

export const SHOTS = [
  // 1 — IGNITION. Black stage, low across the nose. A softbox sweeps over the
  // hood; the full-width light bar lights from the centre outward.
  {
    world: 'studio', t0: 0, t1: 4.2, samples: 10,
    at(t, { car, world }) {
      const p = prog(t, 0, 4.2);
      pose(car, () => V(0, 0, 0), t, { turb: 0, yawHint: V(1, 0, 0) });
      const ign = prog(t, 1.3, 2.3);
      const flick = t < 1.3 ? 0 : t < 1.36 ? .6 : t < 1.42 ? .1 : t < 1.5 ? 1 : 1;
      car.set({ blade: flick, reveal: easeOut(ign) * 1.02, tail: 0, ductGlow: 0, spin: 0, gear: 0 });
      const s = world.studio;
      s.sweep.intensity = 14 * smooth(prog(t, .1, .6)) * (1 - smooth(prog(t, 3.5, 4.2)));
      s.sweep.width = .9; s.sweep.height = 8;
      s.sweep.position.set(lerp(4.6, -2.6, easeInOut(prog(t, .1, 4.1))), 2.3, -.6);
      s.sweep.lookAt(s.sweep.position.x - .3, 0, -.4);
      s.haze.material.uniforms.uAmt.value = .45;
      s.setDoor(0, 0); s.floorU.uStage.value = 9;
      world.setEnvIntensity(lerp(.05, .2, smooth(p)));
      floorDust(t, world);
      const cp = V(lerp(5.05, 4.55, easeOut(p)), lerp(.47, .55, p), lerp(-.55, -.35, p)).add(shake(t, .003, 1));
      const lk = V(2.0, lerp(.68, .7, p), lerp(-.1, -.02, p));
      return {
        cam: { pos: cp, look: lk, focal: 45, focus: cp.distanceTo(V(2.4, .6, -.1)), fstop: 1.8 },
        look: { exposure: 1.2, bloomAmt: .08, streakAmt: .06, fade: smooth(prog(t, 0, .5)), vignette: .7 },
      };
    },
  },
  // 2 — WAKE. From above the left fenders: each fan ring lights, its rotor
  // spins up, one after another.
  {
    world: 'studio', t0: 4.2, t1: 8.0, samples: 9,
    at(t, { car, world }) {
      const p = prog(t, 4.2, 8.0);
      pose(car, () => V(0, 0, 0), t, { turb: 0, yawHint: V(1, 0, 0) });
      // DUCTS order: FR, FL, RR, RL. Rear-left first, toward the camera's path.
      const at0 = [5.75, 5.0, 5.35, 4.6];
      const glow = at0.map(a => { const o = prog(t, a, a + .1); return o * (1 + .8 * Math.exp(-Math.max(0, t - a - .1) * 5)); });
      const spin = at0.map(a => smooth(prog(t, a + .05, a + 1.7)));
      car.set({ blade: 1, tail: smooth(prog(t, 4.2, 4.5)), ductGlow: glow, spin, rpmAngle: t * 45, gear: 0 });
      const s = world.studio;
      s.sweep.intensity = 0; s.haze.material.uniforms.uAmt.value = .5; s.setDoor(0, 0); s.floorU.uStage.value = 9;
      floorDust(t, world);
      world.setEnvIntensity(lerp(.22, .38, p));
      const e = easeInOut(p);
      const cp = V(lerp(-3.3, -.2, e), lerp(2.15, 1.95, e), lerp(-3.0, -2.85, e)).add(shake(t, .005, 2));
      const lk = V(lerp(-1.65, .9, e), .62, -1.15);
      return {
        cam: { pos: cp, look: lk, focal: 32, focus: cp.distanceTo(V(lk.x, .75, -1.2)), fstop: 2.4 },
        look: { exposure: 1.15, bloomAmt: .085, streakAmt: .05, vignette: .65 },
      };
    },
  },
  // 3 — LIFT. Wide and low from the front quarter: the craft leaves the floor.
  {
    world: 'studio', t0: 8.0, t1: 11.6, samples: 9,
    at(t, { car, world }) {
      const p = prog(t, 8.0, 11.6);
      pose(car, tt => V(0, lift(tt), 0), t, { turb: smooth(prog(t, 8.6, 9.4)), yawHint: V(1, 0, 0) });
      car.set({ blade: 1, tail: 1, ductGlow: 1 + .5 * smooth(prog(t, 8.3, 8.7)) * (1 - smooth(prog(t, 9.2, 10))), spin: 1,
        rpmAngle: t * 60, gear: smooth(prog(t, 9.0, 9.8)) });
      const s = world.studio;
      s.sweep.intensity = 0; s.haze.material.uniforms.uAmt.value = .7; s.setDoor(0, 0); s.floorU.uStage.value = 11;
      floorDust(t, world);
      world.setEnvIntensity(.95);
      s.haze.material.uniforms.uAmt.value = 1.1;
      const cp = V(lerp(5.9, 5.2, p), .3, lerp(-4.0, -3.5, p)).add(shake(t, .01 + .025 * smooth(prog(t, 8.5, 9.2)) * (1 - smooth(prog(t, 9.6, 10.6))), 3));
      const lk = V(.2, .45 + lift(t) * .85, 0);
      return {
        cam: { pos: cp, look: lk, focal: 26, focus: cp.distanceTo(V(0, lift(t) + .6, 0)), fstop: 3.2 },
        look: { exposure: 1.1, bloomAmt: .075, streakAmt: .045, vignette: .6 },
      };
    },
  },
  // 4 — EXIT. From behind: the hangar door opens on the evening and the
  // craft accelerates out through it.
  {
    world: 'studio', t0: 11.6, t1: 14.6, samples: 10,
    at(t, { car, world }) {
      const go = 12.7, acc = 8.5;
      const path = tt => { const tau = Math.max(0, tt - go); return V(acc * .5 * tau * tau, 1.45 + .18 * tau * tau, 0); };
      pose(car, path, t, { yawHint: V(1, 0, 0), bodyShare: .6 });
      car.set({ blade: 1, tail: 1, ductGlow: 1.2, spin: 1, rpmAngle: t * 70, gear: 1 });
      const s = world.studio;
      const open = easeInOut(prog(t, 11.7, 13.3));
      s.setDoor(open, 1); s.floorU.uStage.value = 40;
      floorDust(t, world);
      s.haze.material.uniforms.uAmt.value = .6;
      world.setEnvIntensity(.5);
      const cp = V(-8.4 + .9 * prog(t, 11.6, 14.6), .95, .7).add(shake(t, .012, 4));
      const cpos = car.group.position;
      const lk = V(Math.max(4, cpos.x + 4), 1.45, 0);
      return {
        cam: { pos: cp, look: lk, focal: 40, focus: cp.distanceTo(cpos), fstop: 2.8 },
        look: { exposure: lerp(1.1, .6, smooth(prog(t, 11.8, 13.6))), bloomAmt: .09, streakAmt: .06, vignette: .55,
          fade: 1 + 1.4 * smooth(prog(t, 14.25, 14.6)) },
      };
    },
  },
];

// ---------------------------------------------------------------- open water
// Shared per-sample work over the sea: attitude from the path, the downwash
// trail the water shader reads, and the spray pool.
function overWater(t, car, world, path, { t0, t1, rpm = 80, bodyShare = .6, turb = 1 } = {}) {
  const att = pose(car, path, t, { bodyShare, turb });
  car.set({ blade: 1, tail: 1, ductGlow: 1, spin: 1, rpmAngle: t * rpm, gear: 1 });
  const trail = [];
  for (let j = 0; j < TRAIL_N; j++) {
    const age = j * .1, p = path(Math.max(t0, t - age));
    trail.push(t - age < t0 ? [0, 0, 999, 999] : [p.x, p.z, p.y, age]);
  }
  const m = car.group.matrixWorld;
  const v = flightState(path, t).v;
  const fans = DUCTS.map(([x, z]) => {
    const w = new THREE.Vector3(x, 0, z).applyMatrix4(m).sub(car.group.position);
    return [w.x, w.z, v.x, v.z];
  });
  world.spray.update(t, t0, t1, path, fans);
  return { att, trail, v };
};

const memo = new Map();
const once = (k, f) => { if (!memo.has(k)) memo.set(k, f()); return memo.get(k); };

// 5 — CHASE. Low over the water toward the sun, a helicopter behind it.
const T5 = [14.6, 20.2];
const path5 = t => { const u = t - T5[0]; return V(56 * u, 2.7 + .3 * Math.sin(u * 1.25) + .12 * Math.sin(u * 2.7), 7 * Math.sin(u * .62) + .6 * Math.sin(u * 1.4 + 1)); };
// 6 — FLY-BY. Camera on the water; the craft comes out of the sun and passes.
const T6 = [20.2, 23.2];
const X6 = 112, V6 = 66, PASS6 = T6[0] + X6 / V6;          // the moment it passes the camera
const path6 = t => { const u = t - T6[0], a = Math.max(0, t - PASS6 - .25);
  return V(X6 - V6 * u, 3.0 + .25 * Math.sin(u * 1.7) + 1.5 * a * a, 4.6 + .4 * u + 3.2 * a * a); };
// 7 — SUN. 300 mm from far away: it crosses the sun's disc and climbs.
const T7 = [23.2, 28.6];
const TAN_SUN = Math.tan(.035);
const path7 = t => { const u = t - T7[0]; const x = 300 + 46 * u; return V(x, 1.6 + x * TAN_SUN - 5.0 + 1.6 * u + .6 * u * u, 15 - 8.2 * u - .35 * u * u); };

SHOTS.push(
  {
    world: 'ocean', t0: T5[0], t1: T5[1], samples: 9,
    at(t, { car, world }) {
      const { trail } = overWater(t, car, world, path5, { t0: T5[0] - 3, t1: T5[1] });
      // The helicopter slowly comes round from behind to the craft's flank.
      const follow = once('cam5', () => springFollow(tt => {
        const p = path5(tt), v = flightState(path5, tt).v.setY(0).normalize();
        const side = new THREE.Vector3(-v.z, 0, v.x), k = easeInOut(prog(tt, T5[0], T5[1]));
        return p.clone().addScaledVector(v, lerp(-15, -10, k)).addScaledVector(side, lerp(1.2, 4.0, k)).add(V(0, lerp(.9, .5, k), 0));
      }, T5[0] - 2, T5[1] + .2, { omega: 2.4 }));
      const cp = follow(t).add(shake(t, .06, 5));
      const p = path5(t), fwd = flightState(path5, t).v.setY(0).normalize();
      const lk = p.clone().addScaledVector(fwd, 2.5).add(V(0, 1.15, 0));
      return {
        time: t, trail,
        cam: { pos: cp, look: lk, focal: 35, focus: cp.distanceTo(p), fstop: 2.8, roll: fbm1(t * .5, 8) * .02 },
        look: { exposure: 1.0, bloomAmt: .07, streakAmt: .05, vignette: .5, threshold: 1.6,
          fade: lerp(2.4, 1, smooth(prog(t, T5[0], T5[0] + .45))) },
      };
    },
  },
  {
    // A faster shutter (≈125°) than the rest: at 66 m/s and 5 m a 180° smear hides the car.
    world: 'ocean', t0: T6[0], t1: T6[1], samples: 10, shutter: .35,
    at(t, { car, world }) {
      const { trail } = overWater(t, car, world, path6, { t0: T6[0] - 3, t1: T6[1], rpm: 90 });
      const cp = V(0, 1.35, 0).add(shake(t, .02, 6));
      const aim = once('aim6', () => springFollow(tt => path6(tt).add(V(0, .4, 0)), T6[0] - 1.5, T6[1] + .2, { omega: 5 }));
      const lk = aim(t);
      const p = path6(t);
      return {
        time: t, trail,
        cam: { pos: cp, look: lk, focal: 24, focus: Math.max(4, cp.distanceTo(p)), fstop: 2.2 },
        look: { exposure: 1.0, bloomAmt: .075, streakAmt: .055, vignette: .5, threshold: 1.6 },
      };
    },
  },
  {
    world: 'ocean', t0: T7[0], t1: T7[1], samples: 9,
    at(t, { car, world }) {
      const { trail } = overWater(t, car, world, path7, { t0: T7[0] - 3, t1: T7[1], rpm: 90 });
      const cp = V(0, 1.6, 0).add(shake(t, .004, 7));
      const sunPt = V(330, 1.6 + 330 * TAN_SUN, 0);
      const aim = once('aim7', () => springFollow(tt => {
        const p = path7(tt), w = smooth(prog(tt, T7[0] + 2.0, T7[0] + 4.0));
        return sunPt.clone().lerp(p, .3 + .55 * w);
      }, T7[0] - 1, T7[1] + .2, { omega: 2.2 }));
      const p = path7(t);
      return {
        time: t, trail,
        dome: true,
        cam: { pos: cp, look: aim(t), focal: 300, focus: cp.distanceTo(p), fstop: 4 },
        look: { exposure: .3, bloomAmt: .1, streakAmt: .08, vignette: .5, threshold: 2.5, sat: 1.1,
          fade: 1 - smooth(prog(t, T7[1] - .7, T7[1])) },
      };
    },
  },
);

// 8 — END CARD. The light bar from the opening lights once more, then the
// mark, the name, one line, the address. The type is DOM (crisp, real
// fonts); the light is rendered, so it blooms and carries the film grain.
const T8 = [28.6, 34.0];
SHOTS.push({
  world: 'card', t0: T8[0], t1: T8[1], samples: 2, shutter: 0,
  at(t, { world }) {
    const u = world.card.uniforms;
    u.uReveal.value = easeOut(prog(t, 28.95, 29.9));
    u.uK.value = (t < 28.95 ? 0 : t < 29.0 ? .5 : t < 29.05 ? .1 : 1) * lerp(1, .42, smooth(prog(t, 29.9, 31.2)));
    u.uGlow.value = smooth(prog(t, 29.2, 30.6));
    return {
      cam: { pos: V(0, 0, 5), look: V(0, 0, 0), focal: 50, focus: 5, fstop: 16 },
      look: { exposure: 1, bloomAmt: .09, streakAmt: .09, vignette: .5, threshold: 1.2, lift: [.0015, .0015, .0022], fade: 1 - smooth(prog(t, 33.35, 34.0)) },
    };
  },
});

const el = id => document.getElementById(id);
function fadeIn(node, t, a, b, { rise = 14, blur = 6 } = {}) {
  const p = smooth(prog(t, a, b));
  node.style.opacity = p;
  node.style.transform = `translateY(${(1 - p) * rise}px)`;
  node.style.filter = blur ? `blur(${(1 - p) * blur}px)` : '';
  return p;
}
// DOM layer for any t; shown only during the end card.
export function overlay(t) {
  const card = el('card');
  const on = t >= T8[0] && t < T8[1];
  card.style.display = on ? 'block' : 'none';
  if (!on) return;
  const out = 1 - smooth(prog(t, 33.35, 34.0));
  card.style.opacity = out;
  fadeIn(el('mark'), t, 29.55, 30.6, { rise: 10, blur: 8 });
  const w = fadeIn(el('word'), t, 30.0, 31.1, { rise: 0, blur: 5 });
  el('word').style.letterSpacing = `${lerp(.42, .3, easeOut(w))}em`;
  fadeIn(el('tag'), t, 30.75, 31.6, { rise: 8, blur: 3 });
  fadeIn(el('what'), t, 31.5, 32.2, { rise: 8, blur: 0 });
  fadeIn(el('url'), t, 31.75, 32.45, { rise: 8, blur: 0 });
}

// ---------------------------------------------------------------- sound
// Cues for ../../sfx.js (voices in ../../film-audio.js), on the film's clock.
// The fly-by's Doppler and loudness come from this file's own geometry: the
// real distance and closing speed between the craft and the camera.
function flybyPoints() {
  const aim = once('aim6', () => springFollow(tt => path6(tt).add(V(0, .4, 0)), T6[0] - 1.5, T6[1] + .2, { omega: 5 }));
  const cam = V(0, 1.35, 0), pts = [], dt = .01;
  for (let t = T6[0]; t <= T6[1] + 1e-6; t += .02) {
    const d = tt => path6(tt).distanceTo(cam);
    const dir = aim(t).sub(cam).normalize(), right = new THREE.Vector3().crossVectors(dir, V(0, 1, 0)).normalize();
    const to = path6(t).sub(cam).normalize();
    pts.push([+t.toFixed(3), d(t), -(d(t + dt) - d(t - dt)) / (2 * dt), clamp(to.dot(right) * 1.6, -1, 1)]);
  }
  return pts;
}
export function soundCues() {
  const A = (t0, pts) => pts.map(([t, v]) => [t - t0, v]);
  const cues = [
    { k: 'film:drone', t: 0, end: 28.6, note: 38, g: .16, amp: [[0, 0], [1.4, .55], [8, .8], [14.6, 1], [24.4, 1.15], [28.55, 1.25], [28.6, 0]] },
    { k: 'film:ignite', t: 1.3, flicks: [0, .06, .12, .2], g: .45, rv: .4 },
    { k: 'film:pad', t: 1.6, dur: 6.4, notes: [50, 57, 60, 64], g: .1, att: 3, rel: 2.4, cut: [[0, 300], [6, 1200]] },
    { k: 'film:spin', t: 4.6, pan: -.5 }, { k: 'film:spin', t: 5.0, pan: -.2 }, { k: 'film:spin', t: 5.35, pan: .2 }, { k: 'film:spin', t: 5.75, pan: .5 },
    { k: 'film:hum', t: 4.8, end: 14.6, g: .28, lvl: A(4.8, [[4.8, 0], [6.2, .35], [8.5, .42], [8.75, .8], [9.6, .6], [12.6, .62], [13.4, .95], [14.6, .7]]),
      pit: A(4.8, [[4.8, .6], [6.6, 1], [8.5, 1], [8.75, 1.18], [9.6, 1.06], [12.6, 1.06], [13.6, 1.3]]) },
    { k: 'film:boom', t: 8.58, g: .32, rv: .35 }, { k: 'film:whoosh', t: 8.45, dur: 1.5, g: .3, from: -.3, to: .3 },
    { k: 'film:pad', t: 8.0, dur: 3.6, notes: [46, 53, 57, 62, 64], g: .1, att: 1.6, rel: 1.2, cut: [[0, 500], [3.6, 1600]] },
    { k: 'film:rumble', t: 11.7, dur: 1.7, g: .5 },
    { k: 'film:pad', t: 11.6, dur: 3.0, notes: [43, 50, 53, 57, 62], g: .11, att: 1.2, rel: .3, cut: [[0, 600], [3, 3200]] },
    { k: 'film:whoosh', t: 12.75, dur: 1.7, g: .35, from: 0, to: 0 },
    { k: 'film:riser', t: 13.1, dur: 1.5, g: .4 },
    { k: 'film:boom', t: 14.6, g: .75, rv: .5 },
    { k: 'film:wind', t: 14.6, end: 28.6, g: .2, amp: A(14.6, [[14.6, 0], [14.9, .75], [20.2, .8], [PASS6, .9], [24.4, .55], [28.6, .5]]) },
    { k: 'film:hum', t: 14.6, end: 20.25, g: .22, lvl: [[0, .5], [5.6, .55], [5.65, 0]], pit: [[0, 1.22]] },
    { k: 'film:pulse', t: 14.6, end: 28.55, bpm: 100, bar: 1.2, g: .2,
      chords: [[50, 57, 62, 65], [46, 53, 58, 62], [41, 48, 53, 57], [48, 55, 60, 64]],
      cut: A(14.6, [[14.6, 500], [20.2, 1800], [PASS6 - .3, 650], [PASS6 + .4, 2200], [28.5, 3600]]),
      amp: A(14.6, [[14.6, 0], [15.0, 1], [PASS6 - .3, .55], [PASS6 + .4, 1], [28.5, 1.25]]) },
    { k: 'film:pad', t: 14.6, dur: 5.6, notes: [38, 50, 57, 62, 65], g: .075, att: 1.5, rel: .8, cut: [[0, 700], [5.6, 1500]] },
    { k: 'film:flyby', t: T6[0], pts: flybyPoints(), g: 1 },
    { k: 'film:boom', t: PASS6 + .03, g: .38, rv: .3 },
    { k: 'film:pad', t: 20.2, dur: 8.4, notes: [46, 53, 58, 62, 65, 69], g: .13, att: 4, rel: .2, cut: [[0, 600], [8.4, 4200]], amp: [[0, .6], [8.4, 1.3]] },
    { k: 'film:riser', t: 26.9, dur: 1.7, g: .45 },
    // End card: the light bar ignites with a deep hit; a held chord; three bell notes.
    { k: 'film:ignite', t: 28.95, flicks: [0, .05, .1], g: .35, rv: .5 },
    { k: 'film:boom', t: 28.95, g: .85, rv: .65 },
    { k: 'film:pad', t: 29.0, dur: 4.3, notes: [50, 57, 64, 69, 74], g: .1, att: 1.0, rel: 1.6, cut: [[0, 900], [2, 2600], [4.3, 1400]] },
    { k: 'film:bell', t: 30.05, note: 69, g: .09, pan: -.3 }, { k: 'film:bell', t: 30.65, note: 74, g: .08, pan: .15 }, { k: 'film:bell', t: 31.45, note: 76, g: .075, pan: .4 },
  ];
  return cues;
}

// ?debug=1: a lit turntable for judging the model — t = 0 … 5 picks a view.
const VIEWS = [[5.2, 1.6, -5.0, 0], [0, 1.0, -8.5, 0], [-5.6, 1.9, -4.2, 0], [.01, 9, 0, 0], [6.5, .45, -2.2, .6]];
export const DEBUG_SHOTS = VIEWS.map((v, i) => ({
  world: 'studio', t0: i, t1: i + 1, samples: 4,
  at(t, { car, world }) {
    pose(car, () => V(0, 0, 0), t, { turb: 0, yawHint: V(1, 0, 0) });
    car.set({ blade: 1, tail: 1, ductGlow: 1, spin: 0, gear: 0 });
    world.studio.sweep.intensity = 0; world.studio.setDoor(0, 0); world.setEnvIntensity(1.4);
    world.studio.haze.material.uniforms.uAmt.value = 1;
    const cp = V(v[0], v[1], v[2]);
    return { cam: { pos: cp, look: V(0, v[3] + .55, 0), focal: 35, focus: cp.length(), fstop: 16 }, look: { exposure: 1.2 } };
  },
}));

export const DURATION = SHOTS[SHOTS.length - 1].t1;
