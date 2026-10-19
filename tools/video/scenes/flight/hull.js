// The craft's hard body as one sculpted surface: a signed-distance model
// (fuselage + two side pontoons blended with a wide fillet, four fan bores cut
// through the pontoons) polygonised with marching cubes, normals from the
// field's gradient. Doing it this way gives the integrated, cast-in-one-piece
// look of a concept car instead of parts bolted together.
//
// Units: metres. Local axes +X forward, +Y up, +Z right.
import * as THREE from 'three';
import { edgeTable, triTable } from 'three/addons/objects/MarchingCubes.js';
import { profile } from './util.js';

export const L2 = 2.45;
export const DUCT_Y = .58, DUCT_RI = .38;
export const DUCTS = [[1.5, 1.2], [1.5, -1.2], [-1.55, 1.2], [-1.55, -1.2]];

// ---- fuselage profiles (x → metres)
const yb = profile([[-L2, .46], [-2.3, .33], [-2.0, .27], [-1.0, .25], [1.3, .25], [2.0, .29], [2.3, .38], [L2, .44]]);
const yt = profile([[-L2, .84], [-2.36, .93], [-2.15, .975], [-1.5, .955], [-.6, .93], [.5, .89], [1.2, .815], [1.8, .70], [2.2, .61], [L2, .565]]);
const ysh = profile([[-L2, .62], [-2.0, .61], [0, .6], [1.8, .565], [L2, .5]]);
const wid = profile([[-L2, .62], [-2.15, .70], [-1.55, .70], [-.6, .86], [.3, .87], [1.0, .78], [1.5, .69], [2.0, .58], [2.3, .45], [L2, .37]]);
const nTop = profile([[-L2, 2.4], [-1.6, 2.9], [1.0, 2.8], [2.0, 2.4], [L2, 2.2]]);
const nBot = profile([[-L2, 2.6], [-1.5, 3.6], [1.5, 3.6], [L2, 2.4]]);

// ---- pontoons: plan half-width, half-height and centre line
const PX0 = -2.42, PX1 = 2.14;
const TAIL = -2.27;                        // Kamm tail: one flat rear face across the full width
// Fender-like at the fans (the craft's "wheel arches"), a low waist between.
const pw = profile([[PX0, .30], [-2.2, .4], [-1.95, .44], [-1.55, .475], [-1.0, .38], [0, .21], [1.0, .38], [1.5, .475], [1.85, .41], [2.02, .3], [PX1, .17]]);
const ph = profile([[PX0, .13], [-2.2, .19], [-1.95, .22], [-1.55, .26], [-.8, .15], [0, .1], [.8, .15], [1.5, .27], [1.85, .22], [2.02, .16], [PX1, .1]]);
const pz = profile([[PX0, 1.15], [-1.55, 1.2], [0, 1.0], [1.5, 1.2], [PX1, 1.1]]);
const py = profile([[PX0, .56], [-1.55, .6], [0, .5], [1.5, .6], [PX1, .55]]);

// Canopy (separate glass surface).
// A fastback greenhouse: long, low, tapering into the rear deck.
const CX0 = -1.95, CX1 = 1.27;
const cwid = profile([[CX0, .04], [-1.5, .42], [-.7, .66], [.15, .67], [.75, .52], [1.1, .28], [CX1, .02]]);
const ctop = profile([[CX0, .985], [-1.3, 1.1], [-.5, 1.19], [.15, 1.19], [.7, 1.09], [1.08, .955], [CX1, .85]]);

const smin = (a, b, k) => { const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - h * h * k * .25; };
const smax = (a, b, k) => -smin(-a, -b, k);

// Per-x section parameters, so a slice of the grid evaluates the profiles once.
function sliceF(x) {
  const ys = ysh(x);
  return { w: wid(x), ys, top: yt(x), bot: yb(x), nt: nTop(x), nb: nBot(x), on: Math.abs(x) <= L2 };
}
function sliceP(x) {
  return { w: pw(x), h: ph(x), z: pz(x), y: py(x), on: x >= PX0 - .3 && x <= PX1 + .3 };
}
function sliceC(x) {
  const base = yt(x) - .14;
  return { w: cwid(x), base, h: ctop(x) - base, on: x >= CX0 && x <= CX1 };
}

// Superellipse section distance, scaled to metres near the surface.
function secDist(dz, dy, w, hu, hd, nu, nd) {
  const up = dy >= 0, h = up ? hu : hd, n = up ? nu : nd;
  if (w < 1e-3 || h < 1e-3) return .2;
  const r = Math.pow(Math.pow(Math.abs(dz) / w, n) + Math.pow(Math.abs(dy) / h, n), 1 / n);
  return (r - 1) * Math.min(w, h) * .92;
}

function hullD(x, y, z, F, P) {
  let d = secDist(z, y - F.ys, F.w, F.top - F.ys, F.ys - F.bot, F.nt, F.nb);
  d = smax(d, x - L2, .17);                 // rounded nose
  if (P.on) {
    let dp = .3;
    const az = Math.abs(z);
    dp = secDist(az - P.z, y - P.y, P.w, P.h, P.h * .9, 2.7, 3.2);
    dp = smax(dp, x - PX1, .2);
    d = smin(d, dp, .22);
  }
  // The cut tail, leaning forward a little toward the top.
  d = smax(d, -(x - TAIL) + .14 * (y - .6), .035);
  // Fan bores, cut after the blend so the fillet never fills them.
  for (const [cx, cz] of DUCTS) {
    const r = Math.hypot(x - cx, z - cz);
    if (r < DUCT_RI + .12) d = smax(d, DUCT_RI - r, .045);
  }
  return d;
}
function canopyD(x, y, z, C) {
  if (!C.on || C.w < 1e-3) return .2;
  const dy = y - C.base;
  if (dy < -.08) return -dy - .08 + .001;
  return secDist(z, Math.max(dy, 0), C.w, C.h, .01, 2.7, 2.7);
}

export const hullSDF = (x, y, z) => hullD(x, y, z, sliceF(x), sliceP(x));
export const canopySDF = (x, y, z) => canopyD(x, y, z, sliceC(x));

// Marching cubes over a box, with shared vertices and gradient normals.
function polygonise(fieldAt, sdf, box, step) {
  const [x0, y0, z0, x1, y1, z1] = box;
  const nx = Math.ceil((x1 - x0) / step) + 1, ny = Math.ceil((y1 - y0) / step) + 1, nz = Math.ceil((z1 - z0) / step) + 1;
  const F = new Float32Array(nx * ny * nz);
  const id = (i, j, k) => i + nx * (j + ny * k);
  for (let i = 0; i < nx; i++) {
    const x = x0 + i * step, ev = fieldAt(x);
    for (let k = 0; k < nz; k++) for (let j = 0; j < ny; j++) F[id(i, j, k)] = ev(y0 + j * step, z0 + k * step);
  }
  const pos = [], idx = [], edgeVert = new Map();
  // Bourke corner c → grid offset (three's tables use this order).
  const CO = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]];
  const ED = [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]];
  const val = new Float32Array(8), cid = new Int32Array(8), ev = new Int32Array(12);
  for (let k = 0; k < nz - 1; k++) for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
    let ci = 0;
    for (let c = 0; c < 8; c++) {
      const g = id(i + CO[c][0], j + CO[c][1], k + CO[c][2]);
      cid[c] = g; val[c] = F[g];
      if (val[c] > 0) ci |= 1 << c;            // three's tables mark "outside" corners
    }
    const bits = edgeTable[ci];
    if (!bits) continue;
    for (let e = 0; e < 12; e++) {
      if (!(bits & (1 << e))) continue;
      const a = cid[ED[e][0]], b = cid[ED[e][1]];
      const key = a < b ? a * 8 + (b - a === 1 ? 0 : b - a === nx ? 1 : 2) : b * 8 + (a - b === 1 ? 0 : a - b === nx ? 1 : 2);
      let v = edgeVert.get(key);
      if (v === undefined) {
        const va = val[ED[e][0]], vb = val[ED[e][1]], t = va / (va - vb);
        const A = CO[ED[e][0]], B = CO[ED[e][1]];
        pos.push(x0 + (i + A[0] + (B[0] - A[0]) * t) * step, y0 + (j + A[1] + (B[1] - A[1]) * t) * step, z0 + (k + A[2] + (B[2] - A[2]) * t) * step);
        v = pos.length / 3 - 1; edgeVert.set(key, v);
      }
      ev[e] = v;
    }
    const o = ci << 4;
    for (let t = 0; triTable[o + t] !== -1; t += 3) idx.push(ev[triTable[o + t]], ev[triTable[o + t + 1]], ev[triTable[o + t + 2]]);
  }
  const nrm = new Float32Array(pos.length), h = step * .35;
  for (let v = 0; v < pos.length; v += 3) {
    const x = pos[v], y = pos[v + 1], z = pos[v + 2];
    let gx = sdf(x + h, y, z) - sdf(x - h, y, z), gy = sdf(x, y + h, z) - sdf(x, y - h, z), gz = sdf(x, y, z + h) - sdf(x, y, z - h);
    const l = Math.hypot(gx, gy, gz) || 1; nrm[v] = gx / l; nrm[v + 1] = gy / l; nrm[v + 2] = gz / l;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(nrm, 3));
  g.setIndex(idx);
  return g;
}

export function hullGeometry(step = .02) {
  return polygonise(x => { const F = sliceF(x), P = sliceP(x); return (y, z) => hullD(x, y, z, F, P); },
    hullSDF, [-L2 - .06, .16, -1.78, L2 + .06, 1.1, 1.78], step);
}
export function canopyGeometry(step = .016) {
  return polygonise(x => { const C = sliceC(x); return (y, z) => canopyD(x, y, z, C); },
    canopySDF, [CX0 - .04, .6, -.72, CX1 + .04, 1.28, .72], step);
}
