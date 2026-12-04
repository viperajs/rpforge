// The whole build, in order. Stops at the first step that fails.
//
//   node unaware-hook-01/build.mjs
import { spawnSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { requireClips } from './lib/env.mjs';
import { loadTake, takeReport } from './lib/take.mjs';

requireClips();
if (!loadTake()) {
  console.error(`unaware-hook-01: the voice take is missing (${takeReport}).`);
  console.error('Make one with: ELEVENLABS_API_KEY=… node unaware-hook-01/voice.mjs');
  process.exit(2);
}
const here = dirname(fileURLToPath(import.meta.url));
for (const step of ['overlay', 'audio', 'render', 'sheet', 'check']) {
  const r = spawnSync(process.execPath, [join(here, `${step}.mjs`)], { stdio: 'inherit' });
  if (r.status !== 0) { console.error(`build: ${step} failed`); process.exit(r.status ?? 1); }
}
