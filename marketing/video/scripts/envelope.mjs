/**
 * The take's loudness in 10 ms steps (dBFS), for finding where words really
 * start and end and where the silences between them are — the transcriber's
 * word times can be a quarter of a second off ("Five" in the Noah take).
 */
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
export const STEP = 0.01;

export function envelope(file) {
  const r = spawnSync('npx', ['remotion', 'ffmpeg', '-v', 'error', '-i', file, '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', '-f', 'wav', '-'],
    { cwd: HERE, maxBuffer: 1 << 28 });
  if (r.status !== 0) throw new Error(String(r.stderr));
  const b = r.stdout;
  let o = 12; while (b.toString('ascii', o, o + 4) !== 'data') o += 8 + b.readUInt32LE(o + 4);
  const n = (b.length - o - 8) >> 1, step = 160, db = [];
  for (let i = 0; i + step <= n; i += step) {
    let s = 0; for (let j = i; j < i + step; j++) { const v = b.readInt16LE(o + 8 + j * 2) / 32768; s += v * v; }
    db.push(10 * Math.log10(Math.max(1e-12, s / step)));
  }
  return db;
}
const idx = (db, t) => Math.max(0, Math.min(db.length - 1, Math.round(t / STEP)));
/** The quietest moment in [a, b]. */
export function quietest(db, a, b) {
  let best = Infinity, at = (a + b) / 2;
  for (let i = idx(db, a); i <= idx(db, b); i++) if (db[i] < best) { best = db[i]; at = i * STEP; }
  return { t: at, db: best };
}
/** Is there a real pause (a dip of 15 dB or more under the speech around it) in [a, b]? */
export function pauseIn(db, a, b) {
  const q = quietest(db, a, b), around = Math.max(db[idx(db, a - 0.05)], db[idx(db, b + 0.05)]);
  return around - q.db >= 15 ? q : null;
}
// Sound, as opposed to room noise and breath: 15 dB over the pause's floor and
// at least -45 dBFS (a soft "s" is about -39, the noise between sentences -50
// to -60).
const loud = (db, i, floor) => db[i] > Math.max(floor + 15, -45);
/** Where the sound rises out of the pause at `from` (a word's real start). */
export function riseAfter(db, from, limit) {
  const floor = db[idx(db, from)];
  for (let i = idx(db, from); i <= idx(db, limit); i++) if (loud(db, i, floor)) return i * STEP;
  return null;
}
/** Where the sound falls into the pause at `to` (a word's real end). */
export function fallBefore(db, to, limit) {
  const floor = db[idx(db, to)];
  for (let i = idx(db, to); i >= idx(db, limit); i--) if (loud(db, i, floor)) return (i + 1) * STEP;
  return null;
}
