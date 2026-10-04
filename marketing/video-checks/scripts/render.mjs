// Renders both cuts (H.264 + AAC) into out/. Run `npm run sound` first if the
// timeline or the soundtrack script changed.
import {execFileSync} from 'node:child_process';

for (const [comp, out] of [['Square', 'out/rpforge-checks-1080x1080.mp4'], ['Reels', 'out/rpforge-checks-1080x1920.mp4']]) {
  execFileSync('npx', ['remotion', 'render', 'src/index.ts', comp, out, '--crf=18', '--log=error'], {stdio: 'inherit'});
  console.log(out);
}
