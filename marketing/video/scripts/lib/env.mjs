// Shared paths and the .env.local reader. The key is only ever returned to the
// caller that sends it in a request header: nothing here prints or stores it.
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
export const REPO = resolve(ROOT, '..', '..');

export const paths = {
  script: join(ROOT, 'vo', 'script.json'),
  voCache: join(ROOT, 'vo', 'cache'),
  public: join(ROOT, 'public'),
  audio: join(ROOT, 'public', 'audio'),
  data: join(ROOT, 'src', 'data'),
  out: join(ROOT, 'out'),
  work: join(ROOT, '.work'),
};

/** ELEVENLABS_API_KEY from marketing/video/.env.local, else the repository's
 * .env.local. Returns null when neither file has it. */
export function elevenLabsKey() {
  for (const file of [join(ROOT, '.env.local'), join(REPO, '.env.local')]) {
    if (!existsSync(file)) continue;
    for (const raw of readFileSync(file, 'utf8').split(/\r?\n/)) {
      const m = /^\s*(?:export\s+)?ELEVENLABS_API_KEY\s*=\s*(.*)$/.exec(raw);
      if (!m) continue;
      const value = m[1].trim().replace(/^(['"])(.*)\1$/, '$2');
      if (value) return value;
    }
  }
  return null;
}
