// The film: the three clips conformed, trimmed and cut together, the end card's
// ground, light on every cut, the overlay on top, the master under it.
//
//   node unaware-hook-01/render.mjs
//
// Reads   the clips, .work/…/overlay/*.png (overlay.mjs), .work/…/master.wav (audio.mjs)
// Writes  out/rpforge-unaware-hook-01.mp4          1080 × 1920, 30 fps, H.264 + AAC
//         out/rpforge-unaware-hook-01-cover.jpg    one frame of it (edit.mjs COVER)
import { existsSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { CLIPS, COVER, END, FLASH, FPS, H, W, timeline } from './edit.mjs';
import { ensureDirs, ffmpeg, paths, requireClips } from './lib/env.mjs';

const tl = timeline();
requireClips();
ensureDirs();
for (const [file, step] of [[join(paths.overlay, '0000.png'), 'overlay.mjs'], [paths.master, 'audio.mjs']]) {
  if (!existsSync(file)) { console.error(`render: ${file} is missing — run ${step} first.`); process.exit(1); }
}

const graph = [];
// Each clip: 30 fps, filled to 1080 × 1920 (cropped, never stretched), limited
// range, the frames the edit asks for.
CLIPS.forEach((clip, i) => {
  graph.push(
    `[${i}:v]fps=${FPS},scale=${W}:${H}:force_original_aspect_ratio=increase:flags=lanczos:out_range=tv,crop=${W}:${H},setsar=1,`
    + `trim=start_frame=${clip.in}:end_frame=${clip.in + clip.frames},setpts=PTS-STARTPTS,format=yuv420p[t${i}]`,
  );
  if (clip.punch > 0) {
    // A push-in that lands on the cut: 6% closer on the first frame, home again
    // `punch` frames later.
    const z = `(1+0.06*pow(max(0\\,1-n/${clip.punch})\\,2))`;
    graph.push(`color=c=black:s=${W}x${H}:r=${FPS},format=yuv420p[k${i}]`);
    graph.push(`[t${i}]scale=w='2*trunc(${W / 2}*${z})':h='2*trunc(${H / 2}*${z})':eval=frame:flags=bicubic[z${i}]`);
    graph.push(`[k${i}][z${i}]overlay=x='(W-w)/2':y='(H-h)/2':eval=frame:shortest=1,format=yuv420p[v${i}]`);
  } else {
    graph.push(`[t${i}]null[v${i}]`);
  }
});
// The end card's ground: clip 1's first frame, held — blurred and dimmed under
// the card, then clearing over the last frames until the very last frame is
// the film's first, so the loop has no seam.
const lastHeld = END.frames - 1 - END.release;
graph.push(`[v0]split[v0a][first]`);
graph.push(`[first]trim=end_frame=1,loop=loop=${END.frames - 1}:size=1:start=0,setpts=N/${FPS}/TB,split[clean][soft]`);
graph.push(`[soft]gblur=sigma=28,eq=brightness=-0.06:saturation=0.85[blur]`);
graph.push(`[blur][clean]blend=all_expr='A+(B-A)*clip((N-${lastHeld})/${END.release}\\,0\\,1)',trim=end_frame=${END.frames},setpts=PTS-STARTPTS,format=yuv420p[ve]`);
graph.push(`[v0a]${CLIPS.slice(1).map((_, i) => `[v${i + 1}]`).join('')}[ve]concat=n=${CLIPS.length + 1}:v=1:a=0[cut]`);
// The overlay, then light on each cut — over the words too, as light would be.
const overlayInput = CLIPS.length;
const audioInput = CLIPS.length + 1;
const flashes = [];
for (const cut of tl.cuts) {
  FLASH.before.forEach((a, k) => flashes.push([cut - FLASH.before.length + k, a]));
  FLASH.after.forEach((a, k) => flashes.push([cut + k, a]));
}
const light = flashes.map(([frame, alpha]) => `drawbox=x=0:y=0:w=iw:h=ih:color=${FLASH.colour}@${alpha}:t=fill:enable='eq(n\\,${frame})'`).join(',');
graph.push(`[cut][${overlayInput}:v]overlay=format=auto:shortest=1,${light},format=yuv420p[film]`);

const seconds = tl.frames / FPS;
ffmpeg([
  ...CLIPS.flatMap((_, i) => ['-i', paths.clip(i)]),
  '-framerate', String(FPS), '-i', join(paths.overlay, '%04d.png'),
  '-i', paths.master,
  '-filter_complex', graph.join(';'),
  '-map', '[film]', '-map', `${audioInput}:a`,
  '-frames:v', String(tl.frames), '-t', seconds.toFixed(4),
  '-r', String(FPS), '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-profile:v', 'high', '-pix_fmt', 'yuv420p',
  '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
  '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2',
  '-movflags', '+faststart', paths.film,
]);
ffmpeg(['-i', paths.film, '-vf', `select='eq(n\\,${COVER.frame})'`, '-frames:v', '1', '-q:v', '2', paths.cover]);
console.log(`render: ${paths.film} — ${tl.frames} frames, ${seconds.toFixed(2)} s, ${(statSync(paths.film).size / 1e6).toFixed(1)} MB`);
console.log(`render: ${paths.cover} — frame ${COVER.frame}`);
