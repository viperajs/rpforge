// Renders both cuts as H.264 MP4 into out/.
import {execFileSync} from 'node:child_process';

const CUTS = [
  ['Square', 'out/rpforge2-promo-1080x1080.mp4'],
  ['Reels', 'out/rpforge2-promo-1080x1920.mp4'],
];
for (const [comp, out] of CUTS) {
  execFileSync('npx', ['remotion', 'render', 'src/index.ts', comp, out, '--codec=h264', '--crf=20', '--log=error'], {stdio: 'inherit'});
  console.log(out);
}
