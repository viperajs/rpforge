#!/usr/bin/env node
/**
 * Checks a rendered submarine short (default: both videos in out/): the
 * captions against the voice heard in the video (../lib/check.mjs checkSync),
 * and the mix's loudness — about -14 LUFS (-16 to -12) with the true peak at
 * or under -1 dBTP, where Reels, TikTok and Shorts play. Exits 1 on a failure.
 *
 *   node scripts/submarine/check.mjs [video ...]
 */
import path from 'node:path';
import { HERE } from '../lib/key.mjs';
import { checkSync, loudness } from '../lib/check.mjs';
import { CAPTION_FIRST_WORDS, WORDS } from './words.mjs';

const videos = process.argv.length > 2 ? process.argv.slice(2) : ['out/submarine-short-9x16.mp4', 'out/submarine-short-16x9.mp4'];
let ok = true;
for (const v of videos) {
  const file = path.resolve(HERE, v);
  console.log(`\n=== ${path.relative(HERE, file)}`);
  const { lufs, truePeak } = loudness(file), loud = lufs >= -16 && lufs <= -12 && truePeak <= -1;
  console.log(`loudness ${lufs.toFixed(1)} LUFS, true peak ${truePeak.toFixed(1)} dBTP${loud ? '' : '  <-- outside -16..-12 LUFS / -1 dBTP'}\n`);
  const synced = await checkSync(file, WORDS, CAPTION_FIRST_WORDS);
  ok &&= loud && synced;
}
process.exit(ok ? 0 : 1);
