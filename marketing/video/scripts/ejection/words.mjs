/**
 * The ejection take's words on the video's clock, for Node scripts: the same
 * mapping src/ejection/timing.ts makes (../lib/words.mjs), and the caption
 * groups from src/ejection/captions.json.
 */
import fs from 'node:fs';
import path from 'node:path';
import { HERE } from '../lib/key.mjs';
import { videoWords } from '../lib/words.mjs';
import { FILES } from './script.mjs';

export const take = JSON.parse(fs.readFileSync(FILES.timing, 'utf8'));
export const cut = JSON.parse(fs.readFileSync(FILES.cut, 'utf8'));
export const WORDS = videoWords(take, cut);
if (WORDS.length !== 62) throw new Error(`expected 62 words in the take, found ${WORDS.length}`);
export const ws = i => WORDS[i].start, we = i => WORDS[i].end;
const captions = JSON.parse(fs.readFileSync(path.join(HERE, 'src', 'ejection', 'captions.json'), 'utf8'));
export const CAPTION_FIRST_WORDS = new Set(captions.groups.map(g => g[0]));
