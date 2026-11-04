// Every code line the video quotes must be the other generator's line, byte for byte.
//   node check-snippets.mjs <their resource folder>
import fs from 'node:fs';
import path from 'node:path';
import { BUGS } from './src/data.ts';

const root = process.argv[2];
if (!root) { console.error('usage: node check-snippets.mjs <their resource folder>'); process.exit(2); }
let n = 0, bad = 0;
for (const bug of BUGS) for (const block of bug.blocks) {
  const lines = fs.readFileSync(path.join(root, block.file), 'utf8').split(/\r?\n/);
  for (const [ln, text] of block.lines) {
    if (ln === null) continue;
    n++;
    if (lines[ln - 1] !== text) { bad++; console.error(`${block.file}:${ln}\n  file: ${JSON.stringify(lines[ln - 1])}\n  video: ${JSON.stringify(text)}`); }
  }
}
console.log(`${n} quoted lines, ${bad} differ`);
process.exit(bad ? 1 : 0);
