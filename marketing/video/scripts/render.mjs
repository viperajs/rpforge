// Renders the film and its cover.
//
//   node scripts/render.mjs            the video, the audio muxed in, the cover
//   node scripts/render.mjs --cover    the cover only
//
// Writes  out/rpforge-unaware-15s.mp4        1080 × 1920, 30 fps, H.264 + AAC
//         out/rpforge-unaware-15s-cover.jpg  the cover frame
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync } from 'node:fs';
import { cpus } from 'node:os';
import { join } from 'node:path';
import { renderMedia, renderStill } from '@remotion/renderer';
import { paths } from './lib/env.mjs';
import { browserExecutable, chromiumOptions, open } from './lib/remotion.mjs';

export const VIDEO = join(paths.out, 'rpforge-unaware-15s.mp4');
export const COVER = join(paths.out, 'rpforge-unaware-15s-cover.jpg');
// The frame that says the most on its own: the sentence sent, every file of
// the resource written and checked, the caption naming who wrote it.
const COVER_FRAME = 186;

const coverOnly = process.argv.includes('--cover');
const audio = join(paths.audio, 'mix.wav');
if (!coverOnly && !existsSync(audio)) {
  console.error('render: public/audio/mix.wav is missing — run scripts/audio.mjs first.');
  process.exit(1);
}
mkdirSync(paths.out, { recursive: true });
mkdirSync(paths.work, { recursive: true });

const inputProps = { guides: false, audio: false };
const { serveUrl, composition } = await open(inputProps);

if (!coverOnly) {
  const silent = join(paths.work, 'picture.mp4');
  const started = Date.now();
  let last = -1;
  await renderMedia({
    serveUrl, composition, inputProps, browserExecutable, chromiumOptions,
    codec: 'h264', crf: 15, pixelFormat: 'yuv420p', imageFormat: 'jpeg', jpegQuality: 97,
    x264Preset: 'slow', colorSpace: 'bt709', muted: true, enforceAudioTrack: false,
    concurrency: Math.max(1, Math.min(6, cpus().length)),
    outputLocation: silent, overwrite: true,
    onProgress: ({ progress }) => {
      const pct = Math.floor(progress * 10) * 10;
      if (pct !== last) { last = pct; console.log(`render: ${pct}%`); }
    },
  });
  // The picture as rendered, the mastered mix beside it. 15 s exactly: the
  // audio is cut to the picture so the container never reads longer.
  execFileSync('ffmpeg', [
    '-y', '-loglevel', 'error', '-i', silent, '-i', audio,
    '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-ar', '48000',
    '-t', String(composition.durationInFrames / composition.fps), '-movflags', '+faststart', VIDEO,
  ]);
  console.log(`render: wrote ${VIDEO} in ${Math.round((Date.now() - started) / 1000)} s`);
}

await renderStill({
  serveUrl, composition, inputProps, browserExecutable, chromiumOptions,
  frame: COVER_FRAME, output: COVER, imageFormat: 'jpeg', jpegQuality: 93, overwrite: true,
});
console.log(`render: wrote ${COVER} (frame ${COVER_FRAME})`);
