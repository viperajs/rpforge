// Exports the review stills (frames 30, 120, 250, 400, 500, 580) for both
// sizes into stills/, one `npx remotion still` per frame.
import {execFileSync} from 'node:child_process';

const FRAMES = [30, 120, 250, 400, 500, 580];
for (const comp of ['Square', 'Reels']) {
  for (const frame of FRAMES) {
    const out = `stills/${comp.toLowerCase()}-${String(frame).padStart(3, '0')}.png`;
    execFileSync('npx', ['remotion', 'still', 'src/index.ts', comp, out, `--frame=${frame}`, '--log=error'], {stdio: 'inherit'});
    console.log(out);
  }
}
