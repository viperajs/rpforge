// The voice take: where it is kept and how it is read. Imports nothing of the
// edit, so edit.mjs itself can ask when each word is spoken.
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
/** assets/unaware-hook-01/voice/ — the take does not depend on the footage, so
 * a build pointed at other clips (HOOK01_ASSETS) still reads this one unless
 * HOOK01_VOICE says otherwise. */
export const voiceDir = resolve(process.env.HOOK01_VOICE || join(here, '..', '..', 'assets', 'unaware-hook-01', 'voice'));
export const takeAudio = join(voiceDir, 'take.mp3');
export const takeReport = join(voiceDir, 'take.json');

/** The take's record — what was read, by which voice, and every word with the
 * second it starts and ends on — or null when there is no take yet. */
export function loadTake() {
  if (!existsSync(takeReport) || !existsSync(takeAudio)) return null;
  return JSON.parse(readFileSync(takeReport, 'utf8'));
}
