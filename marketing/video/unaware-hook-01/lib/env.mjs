// Paths and the two programs every step shells out to.
import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { CLIPS, NAME } from '../edit.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const video = resolve(here, '..', '..');             // marketing/video
const repo = resolve(video, '..', '..');

// HOOK01_ASSETS / HOOK01_OUT / HOOK01_WORK point a build at other folders: the
// pipeline is tried on stand-in footage that way, without a stand-in ever
// landing in assets/ or out/.
const assets = resolve(process.env.HOOK01_ASSETS || join(video, 'assets', 'unaware-hook-01'));
const out = resolve(process.env.HOOK01_OUT || join(video, 'out'));
const work = resolve(process.env.HOOK01_WORK || join(video, '.work', 'unaware-hook-01'));

export const paths = {
  repo,
  video,
  assets,
  out,
  work,
  frontend: join(repo, 'frontend-react'),
  logo: join(repo, 'promo', 'logo', 'mark.png'),      // the master frontend-react/public/logo-mark.png was cut from
  siteLogo: join(repo, 'frontend-react', 'public', 'logo-mark.png'),
  film: join(out, `${NAME}.mp4`),
  cover: join(out, `${NAME}-cover.jpg`),
  sheet: join(out, `${NAME}-contact-sheet.jpg`),
  overlay: join(work, 'overlay'),
  overlayReport: join(work, 'overlay.json'),
  audioReport: join(work, 'audio.json'),
  music: join(work, 'music.wav'),
  master: join(work, 'master.wav'),
  clip: (i) => join(assets, CLIPS[i].file),
};

export function ensureDirs() {
  for (const d of [paths.out, paths.work, paths.overlay]) mkdirSync(d, { recursive: true });
}

/** The clips the edit needs; stops the build when one is not there. */
export function requireClips() {
  const missing = CLIPS.map((c, i) => paths.clip(i)).filter((f) => !existsSync(f));
  if (missing.length) {
    console.error('unaware-hook-01: these clips are missing —');
    for (const f of missing) console.error(`  ${f}`);
    console.error('Put the three Higgsfield clips there and run the build again.');
    process.exit(2);
  }
}

export function ffmpeg(args, { quiet = true } = {}) {
  execFileSync('ffmpeg', ['-y', '-hide_banner', '-loglevel', quiet ? 'error' : 'info', ...args], { stdio: ['ignore', 'inherit', 'inherit'], maxBuffer: 1 << 28 });
}
/** ffmpeg's stderr as text (filters that print their measurements). */
export function ffmpegLog(args) {
  const r = spawnSync('ffmpeg', ['-hide_banner', '-nostats', ...args], { encoding: 'utf8', maxBuffer: 1 << 28 });
  if (r.status !== 0) throw new Error(`ffmpeg failed:\n${r.stderr.slice(-2000)}`);
  return r.stderr;
}
export function ffprobe(file) {
  const r = spawnSync('ffprobe', ['-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', '-count_frames', file], { encoding: 'utf8', maxBuffer: 1 << 26 });
  if (r.status !== 0) throw new Error(`ffprobe failed on ${file}:\n${r.stderr}`);
  return JSON.parse(r.stdout);
}
/** EBU R128 reading of a file's audio. */
export function loudness(file) {
  const log = ffmpegLog(['-i', file, '-map', '0:a:0', '-af', 'ebur128=peak=true', '-f', 'null', '-']);
  const tail = log.slice(log.lastIndexOf('Summary:'));
  return {
    lufs: Number(/I:\s+(-?[\d.]+) LUFS/.exec(tail)?.[1]),
    lra: Number(/LRA:\s+(-?[\d.]+) LU/.exec(tail)?.[1]),
    peak: Number(/Peak:\s+(-?[\d.]+) dBFS/.exec(tail)?.[1]),
  };
}
