// Which FiveM resource a file belongs to. No `vscode` import.
import { stat } from 'node:fs/promises';
import * as path from 'node:path';

export const MANIFEST = 'fxmanifest.lua';

async function isFile(p: string): Promise<boolean> {
  try {
    return (await stat(p)).isFile();
  } catch {
    return false;
  }
}

/** The nearest folder at or above `start` (a file or a folder) that holds an
 * fxmanifest.lua, or undefined. */
export async function findResourceRoot(start: string): Promise<string | undefined> {
  let dir = path.resolve(start);
  try {
    if (!(await stat(dir)).isDirectory()) dir = path.dirname(dir);
  } catch {
    dir = path.dirname(dir);
  }
  for (;;) {
    if (await isFile(path.join(dir, MANIFEST))) return dir;
    const parent = path.dirname(dir);
    if (parent === dir) return undefined;
    dir = parent;
  }
}

/** `file` as the checker is sent it: relative to the resource folder, with
 * forward slashes. Just the file name when it is not inside `root`. */
export function relativePath(root: string | undefined, file: string): string {
  if (root) {
    const rel = path.relative(root, file);
    if (rel && !leavesRoot(rel)) return rel.split(path.sep).join('/');
  }
  return path.basename(file);
}

/** Whether `file` is `root` itself or inside it. */
export function isInside(root: string, file: string): boolean {
  const rel = path.relative(root, file);
  return rel === '' || !leavesRoot(rel);
}

function leavesRoot(rel: string): boolean {
  return rel === '..' || rel.startsWith(`..${path.sep}`) || path.isAbsolute(rel);
}
