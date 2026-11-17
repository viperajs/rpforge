/**
 * The voice service's API key: ELEVENLABS_API_KEY from .env.local (this
 * folder, then the repository root), else the environment. It is never
 * printed. Without one the request goes out with a placeholder, for a network
 * that adds the key itself.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const HERE = path.dirname(path.dirname(path.dirname(fileURLToPath(import.meta.url))));

export function readKey() {
  for (const file of [path.join(HERE, '.env.local'), path.join(HERE, '..', '..', '.env.local')]) {
    if (!fs.existsSync(file)) continue;
    const m = fs.readFileSync(file, 'utf8').match(/^\s*ELEVENLABS_API_KEY\s*=\s*["']?([^"'\s]+)/m);
    if (m) return m[1];
  }
  return process.env.ELEVENLABS_API_KEY || 'placeholder';
}
