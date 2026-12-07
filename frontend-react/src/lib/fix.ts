import JSZip from 'jszip';
import { EntryTooLarge, readEntry } from './zipRead.ts';

/** Fix my script (2026-10-08), the browser half: read the user's resource zip,
 * decide what is sent to the model (backend fix_input.py applies the same rules
 * to what it receives), refuse Asset Escrow, and — once the fix is back —
 * rebuild the whole resource from the original zip: every file the fix didn't
 * touch is copied byte for byte. Pure (no API calls), so node --test loads it. */

export const ESCROW_MESSAGE = 'This resource is encrypted (Asset Escrow). Only its author can edit it.';
export const FIX_MAX_ZIP_BYTES = 20 * 1024 * 1024;
/** Same as backend model_tiers.FIX_MAX_CODE_BYTES: UTF-8 bytes of the code sent. */
export const FIX_MAX_CODE_BYTES = 250_000;
export const FIX_MAX_CODE_FILES = 300;
/** What one code file, and all of them together, may unpack to while the zip
 * is read. Far above what can be sent (FIX_MAX_CODE_BYTES) so a bundled
 * app.js is still read and left out by its content, and far below what a
 * zip bomb declares. */
export const FIX_ENTRY_MAX_BYTES = 8 * 1024 * 1024;
export const FIX_UNPACKED_MAX_BYTES = 64 * 1024 * 1024;
export const FIX_ERROR_MIN_CHARS = 10;
export const FIX_ERROR_MAX_CHARS = 8000;
const CODE_EXTENSIONS = new Set(['lua', 'js', 'html', 'htm', 'css', 'json']);
const IGNORED_DIRS = new Set(['node_modules', '.git', '__macosx', 'stream']);
const MINIFIED_LINE_CHARS = 3000;
const MINIFIABLE = new Set(['js', 'css', 'json']);
/** How RP Forge's own stylesheet opens (backend `ui_kit.MARKER`). */
export const UI_KIT_MARKER = '/* RP Forge UI kit';
const SKIP_NAMES = new Set(['.DS_Store', 'Thumbs.db']);
const MANIFEST_NAMES = new Set(['fxmanifest.lua', '__resource.lua']);

export type TextEncodingName = 'utf-8' | 'windows-1252';

export interface FixFile { name: string; content: string; encoding: TextEncodingName }

/** What the user attached: the code files sent, the names of everything else,
 * and — for a zip — the zip itself, to rebuild the fixed resource from.
 * 'files': code files attached on their own (readFixFiles), with no folder. */
export interface FixSource {
  kind: 'zip' | 'paste' | 'files';
  label: string;
  files: FixFile[];
  otherFiles: string[];
  codeBytes: number;
  rootPrefix: string;
  zip: Blob | null;
}

/** One file of a finished fix, as the server returns it. */
export interface FixedFile { name: string; content: string; language?: string; encoding?: string }
export interface FixChange { name: string; status: 'modified' | 'added'; diff: string; added: number; removed: number }
export interface FixResultFiles { files: FixedFile[]; changes: FixChange[]; notes_file?: string | null }

export class FixInputError extends Error {
  code: string;
  constructor(message: string, code: string) {
    super(message);
    this.code = code;
  }
}

/** An error toast about a Fix zip: the message for the user, and what the
 * admin visit journey logs instead (toast.tsx → trackEvent takes fixed labels
 * and our own messages, never user content). A FixInputError's message names
 * the user's files, so only its code is logged. */
export function fixErrorToast(e: unknown, fallback: string): { message: string; log: string } {
  return e instanceof FixInputError ? { message: e.message, log: `Fix zip: ${e.code}` }
    : { message: fallback, log: fallback };
}

const baseName = (name: string) => name.slice(name.lastIndexOf('/') + 1);
const extension = (name: string) => {
  const base = baseName(name);
  return base.includes('.') ? base.slice(base.lastIndexOf('.') + 1).toLowerCase() : '';
};

export function isSafePath(name: string): boolean {
  if (!name || name.startsWith('/') || name.includes('\\') || name.includes(':')) return false;
  return name.split('/').every((seg) => seg !== '' && seg !== '.' && seg !== '..');
}

export function isEscrowName(name: string): boolean {
  return baseName(name).toLowerCase().endsWith('.fxap');
}

export function isMinified(name: string, content?: string): boolean {
  const lower = name.toLowerCase();
  if (lower.endsWith('.min.js') || lower.endsWith('.min.css')) return true;
  if (content && MINIFIABLE.has(extension(name))) {
    return content.split('\n').some((line) => line.length > MINIFIED_LINE_CHARS);
  }
  return false;
}

/** The UI kit of a resource RP Forge built: kit.css opening with the kit's
 *  marker. The same file in every such resource and never where a bug is, so
 *  it stays in the zip (backend `fix_input.is_ui_kit`). */
export function isUiKit(name: string, content?: string): boolean {
  if (baseName(name).toLowerCase() !== 'kit.css' || !content) return false;
  return content.replace(/^[\uFEFF \t\r\n]+/, '').startsWith(UI_KIT_MARKER);
}

/** 'code' is sent to the model; 'other' stays in the zip untouched. */
export function classifyPath(name: string, content?: string): 'code' | 'other' {
  const dirs = name.split('/').slice(0, -1);
  if (dirs.some((d) => IGNORED_DIRS.has(d.toLowerCase()))) return 'other';
  if (!CODE_EXTENSIONS.has(extension(name))) return 'other';
  return isMinified(name, content) || isUiKit(name, content) ? 'other' : 'code';
}

/** Text saved as UTF-16: a UTF-16 BOM, or Latin text with a NUL in every
 * other byte — an escrow file's NULs fall anywhere, about one byte in 256.
 * Mirror of backend fix_input.looks_utf16. */
export function looksUtf16(bytes: Uint8Array): boolean {
  if ((bytes[0] === 0xff && bytes[1] === 0xfe) || (bytes[0] === 0xfe && bytes[1] === 0xff)) return true;
  const n = Math.min(bytes.length, 2000);
  let nuls = 0;
  let odd = 0;
  for (let i = 0; i < n; i += 1) {
    if (bytes[i] === 0) {
      nuls += 1;
      odd += i % 2;
    }
  }
  return nuls >= Math.max(2, Math.floor(n / 4)) && (odd >= 0.9 * nuls || odd <= 0.1 * nuls);
}

export const utf16Message = (name: string) => `${name} is saved as UTF-16 text. Save it as UTF-8 (in VS Code: `
  + 'the encoding in the status bar → Save with Encoding → UTF-8) and try again.';

/** Escrow output starts with 'FXAP' (or is binary); compiled Lua with ESC
 * 'Lua'; a UTF-16 file has NULs too, but isn't encrypted. */
export function binaryProblem(bytes: Uint8Array): 'escrow' | 'bytecode' | 'utf16' | null {
  const start = bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf ? 3 : 0;
  const head = String.fromCharCode(...bytes.subarray(start, start + 4));
  if (head === '\x1bLua') return 'bytecode';
  if (head === 'FXAP') return 'escrow';
  if (looksUtf16(bytes)) return 'utf16';
  if (bytes.includes(0)) return 'escrow';
  return null;
}

/** Mirror of backend zip_extract.resource_root_prefix. */
export function resourceRootPrefix(names: string[]): string {
  const manifests = names.filter((n) => MANIFEST_NAMES.has(baseName(n).toLowerCase()));
  if (manifests.length === 1 && manifests[0].includes('/')) {
    const prefix = manifests[0].slice(0, manifests[0].lastIndexOf('/') + 1);
    return names.every((n) => n.startsWith(prefix)) ? prefix : '';
  }
  if (manifests.length) return '';
  const firsts = new Set(names.map((n) => n.split('/')[0]));
  return names.length > 0 && names.every((n) => n.includes('/')) && firsts.size === 1 ? `${[...firsts][0]}/` : '';
}

// ─── Text encodings ─────────────────────────────────────────────────────────

// windows-1252's 0x80-0x9F block; the browser's decoder maps its five unused
// bytes to the C1 code points of the same value, which encode back as is.
const CP1252_HIGH: Record<number, number> = {
  0x20ac: 0x80, 0x201a: 0x82, 0x0192: 0x83, 0x201e: 0x84, 0x2026: 0x85, 0x2020: 0x86, 0x2021: 0x87, 0x02c6: 0x88,
  0x2030: 0x89, 0x0160: 0x8a, 0x2039: 0x8b, 0x0152: 0x8c, 0x017d: 0x8e, 0x2018: 0x91, 0x2019: 0x92, 0x201c: 0x93,
  0x201d: 0x94, 0x2022: 0x95, 0x2013: 0x96, 0x2014: 0x97, 0x02dc: 0x98, 0x2122: 0x99, 0x0161: 0x9a, 0x203a: 0x9b,
  0x0153: 0x9c, 0x017e: 0x9e, 0x0178: 0x9f, 0x81: 0x81, 0x8d: 0x8d, 0x8f: 0x8f, 0x90: 0x90, 0x9d: 0x9d,
};

/** UTF-8 when the bytes are valid UTF-8 (a BOM stays in the text, so it is
 * written back), otherwise windows-1252 — lossless for any byte. */
export function decodeText(bytes: Uint8Array): { text: string; encoding: TextEncodingName } {
  try {
    return { text: new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes), encoding: 'utf-8' };
  } catch {
    return { text: new TextDecoder('windows-1252').decode(bytes), encoding: 'windows-1252' };
  }
}

/** The bytes of a file in its own encoding. A windows-1252 file that gained a
 * character that encoding can't hold is written as UTF-8 instead. */
export function encodeText(text: string, encoding: string = 'utf-8'): Uint8Array<ArrayBuffer> {
  if (encoding === 'windows-1252') {
    const out = new Uint8Array(text.length);
    for (let i = 0; i < text.length; i++) {
      const c = text.charCodeAt(i);
      const b = c < 0x80 || (c >= 0xa0 && c <= 0xff) ? c : CP1252_HIGH[c];
      if (b === undefined) return new TextEncoder().encode(text);
      out[i] = b;
    }
    return out;
  }
  return new TextEncoder().encode(text);
}

export const utf8Length = (text: string) => new TextEncoder().encode(text).length;

// Rounded up: a size over a limit must never read as the limit (250 001 B as
// "250 KB … up to 250 KB"). Backend fix_input._kb agrees.
export const sizeText = (n: number) => (n >= 1000 ? `${Math.ceil(n / 1000)} KB` : `${n} B`);
const mb = (n: number) => `${(n / 1024 / 1024).toFixed(1)} MB`;

/** `maxCodeBytes`: the cap in force (GET /limits fix_code_bytes) — the env can lower it under
 * FIX_MAX_CODE_BYTES, and past twice it the server records a strike. */
function checkSize(files: FixFile[], maxCodeBytes: number = FIX_MAX_CODE_BYTES): number {
  const seen = new Set<string>();
  for (const f of files) {
    if (seen.has(f.name.toLowerCase())) throw new FixInputError(`${f.name} is in the resource twice.`, 'duplicate');
    seen.add(f.name.toLowerCase());
  }
  if (files.length > FIX_MAX_CODE_FILES) {
    throw new FixInputError(`That's more than ${FIX_MAX_CODE_FILES} code files. Fix takes one resource at a time.`,
      'too_many_files');
  }
  const sizes = files.map((f) => ({ name: f.name, size: utf8Length(f.content) }));
  const total = sizes.reduce((sum, f) => sum + f.size, 0);
  if (total > maxCodeBytes) {
    const biggest = [...sizes].sort((a, b) => b.size - a.size).slice(0, 3).map((f) => `${f.name} (${sizeText(f.size)})`);
    throw new FixInputError(
      `This resource has ${sizeText(total)} of code. Fix takes up to ${sizeText(maxCodeBytes)} — leave out files that `
      + `have nothing to do with the error and try again. Biggest: ${biggest.join(', ')}.`, 'too_large');
  }
  return total;
}

const sortFiles = (files: FixFile[]) => files.sort((a, b) => {
  const am = a.name.toLowerCase() === 'fxmanifest.lua' ? 0 : 1;
  const bm = b.name.toLowerCase() === 'fxmanifest.lua' ? 0 : 1;
  return am - bm || a.name.toLowerCase().localeCompare(b.name.toLowerCase());
});

/** Read a resource zip for Fix my script. Throws FixInputError for a zip over
 * 20 MB, Asset Escrow, compiled Lua, no code, or code over 250 KB. */
export async function readFixZip(zipFile: Blob, label: string, maxCodeBytes: number = FIX_MAX_CODE_BYTES):
  Promise<FixSource> {
  if (zipFile.size > FIX_MAX_ZIP_BYTES) {
    throw new FixInputError(`That zip is ${mb(zipFile.size)}. Fix takes zips up to 20 MB — leave out stream/ and `
      + 'other assets; only the code is needed.', 'zip_too_large');
  }
  let zip: JSZip;
  try {
    zip = await JSZip.loadAsync(await zipFile.arrayBuffer());
  } catch {
    throw new FixInputError("That isn't a zip file we can read.", 'bad_zip');
  }
  const entries = Object.values(zip.files).filter((f) => !f.dir && !f.name.startsWith('__MACOSX/')
    && !SKIP_NAMES.has(baseName(f.name)) && isSafePath(f.name));
  if (entries.some((f) => isEscrowName(f.name))) throw new FixInputError(ESCROW_MESSAGE, 'escrow');
  const prefix = resourceRootPrefix(entries.map((f) => f.name));
  const files: FixFile[] = [];
  const otherFiles: string[] = [];
  let unpacked = 0;
  for (const entry of entries) {
    const name = entry.name.slice(prefix.length);
    if (classifyPath(name) !== 'code') { otherFiles.push(name); continue; }
    let bytes: Uint8Array;
    try {
      bytes = await readEntry(entry, Math.min(FIX_ENTRY_MAX_BYTES, FIX_UNPACKED_MAX_BYTES - unpacked));
    } catch (e) {
      if (!(e instanceof EntryTooLarge)) throw new FixInputError("That isn't a zip file we can read.", 'bad_zip');
      throw new FixInputError(unpacked + FIX_ENTRY_MAX_BYTES > FIX_UNPACKED_MAX_BYTES
        ? `This zip's code unpacks to more than ${mb(FIX_UNPACKED_MAX_BYTES)}. Leave out files that have nothing `
          + 'to do with the error and try again.'
        : `${name} unpacks to more than ${mb(FIX_ENTRY_MAX_BYTES)}. Leave it out of the zip and try again.`,
      'too_large');
    }
    unpacked += bytes.length;
    const problem = binaryProblem(bytes);
    if (problem === 'escrow') throw new FixInputError(ESCROW_MESSAGE, 'escrow');
    if (problem === 'bytecode') {
      throw new FixInputError(`${name} is compiled Lua bytecode, not source code. Only its source can be fixed.`,
        'bytecode');
    }
    if (problem === 'utf16') throw new FixInputError(utf16Message(name), 'utf16');
    const { text, encoding } = decodeText(bytes);
    if (classifyPath(name, text) !== 'code') { otherFiles.push(name); continue; }
    files.push({ name, content: text, encoding });
  }
  if (!files.length) {
    throw new FixInputError('No code files in that zip — Fix needs the .lua, .js, .html, .css and .json files.',
      'no_files');
  }
  const codeBytes = checkSize(files, maxCodeBytes);
  return { kind: 'zip', label, files: sortFiles(files), otherFiles: otherFiles.sort(), codeBytes,
    rootPrefix: prefix, zip: zipFile };
}

// ─── Files attached on their own ────────────────────────────────────────────

/** The composer's file pickers: code files, or those and a zip. */
export const FIX_CODE_ACCEPT = [...CODE_EXTENSIONS].map((ext) => `.${ext}`).join(',');
export const FIX_PICK_ACCEPT = `.zip,application/zip,${FIX_CODE_ACCEPT}`;

/** Backend ChatSendRequest.source_name's max_length. */
export const FIX_SOURCE_NAME_MAX_CHARS = 200;
/** Backend fix_input.MAX_PATH_CHARS. */
export const FIX_PATH_MAX_CHARS = 300;

/** A name the server takes as a file's path (fix_input.prepare_fix_files,
 * zip_extract._is_safe_member_name): no '===' or control character — they
 * would break the '=== name ===' text the files travel in — and at most
 * FIX_PATH_MAX_CHARS. A zip's entries go by isSafePath alone, as before. */
function sendableName(name: string): boolean {
  // eslint-disable-next-line no-control-regex
  return isSafePath(name) && name.length <= FIX_PATH_MAX_CHARS && !name.includes('===') && !/[\x00-\x1f\x7f]/.test(name);
}

/** What the composer's file picker got: one .zip, or code files. A zip with
 * other files, or two zips, is refused in one sentence — a zip is a whole
 * resource on its own. `adding`: files added to loose files already attached. */
export function fixAttachKind(names: string[], adding = false): 'zip' | 'files' {
  const zips = names.filter((n) => n.toLowerCase().endsWith('.zip')).length;
  if (zips && (zips > 1 || names.length > 1 || adding)) {
    throw new FixInputError('Attach one .zip on its own, or code files without a zip.', 'mixed_attachment');
  }
  return zips ? 'zip' : 'files';
}

const minifiedMessage = (name: string) => `${name} is minified — Fix needs the source it was built from.`;

/** "client.lua", or "client.lua + 2 more" — at most FIX_SOURCE_NAME_MAX_CHARS,
 * the first name cut short when it is long. */
export function filesLabel(names: string[]): string {
  if (names.length <= 1) {
    const one = names[0] ?? '';
    return one.length > FIX_SOURCE_NAME_MAX_CHARS ? `${one.slice(0, FIX_SOURCE_NAME_MAX_CHARS - 1)}…` : one;
  }
  const more = ` + ${names.length - 1} more`;
  const room = FIX_SOURCE_NAME_MAX_CHARS - more.length;
  return `${names[0].length > room ? `${names[0].slice(0, room - 1)}…` : names[0]}${more}`;
}

/** Code files attached on their own (no zip): read with the zip's rules —
 * Asset Escrow, compiled Lua and UTF-16 refused, windows-1252 kept, a
 * non-code or minified file refused by its name, RP Forge's own kit.css left
 * out, every file at most FIX_ENTRY_MAX_BYTES before it is read, and the
 * code cap in force (GET /limits). A loose file has no folder, so two of the
 * same name (client/main.lua and server/main.lua) can't both be sent: the
 * user is asked for the zip instead. `existing`: loose files attached already,
 * which these are added to (the same file again is taken once). */
export async function readFixFiles(picked: File[], maxCodeBytes: number = FIX_MAX_CODE_BYTES,
  existing: FixSource | null = null): Promise<FixSource> {
  const before = existing?.kind === 'files' ? existing : null;
  const files: FixFile[] = before ? [...before.files] : [];
  const kept: string[] = before ? [...before.otherFiles] : [];
  const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();
  if (picked.some((f) => isEscrowName(f.name))) throw new FixInputError(ESCROW_MESSAGE, 'escrow');
  for (const f of picked) {
    if (!sendableName(f.name)) throw new FixInputError(`'${f.name.slice(0, 80)}' isn't a file name Fix can send.`, 'bad_path');
    if (!CODE_EXTENSIONS.has(extension(f.name))) {
      throw new FixInputError(`${f.name} can't be sent to Fix — only .lua, .js, .html, .css and .json files.`, 'not_code');
    }
    if (isMinified(f.name)) throw new FixInputError(minifiedMessage(f.name), 'not_code');
    if (f.size > FIX_ENTRY_MAX_BYTES) {
      throw new FixInputError(`${f.name} is more than ${mb(FIX_ENTRY_MAX_BYTES)}. Leave it out and try again.`,
        'too_large');
    }
  }
  if (picked.reduce((sum, f) => sum + f.size, 0) > FIX_UNPACKED_MAX_BYTES) {
    throw new FixInputError(`These files add up to more than ${mb(FIX_UNPACKED_MAX_BYTES)}. Leave out files that `
      + 'have nothing to do with the error and try again.', 'too_large');
  }
  for (const f of picked) {
    const bytes = new Uint8Array(await f.arrayBuffer());
    const problem = binaryProblem(bytes);
    if (problem === 'escrow') throw new FixInputError(ESCROW_MESSAGE, 'escrow');
    if (problem === 'bytecode') {
      throw new FixInputError(`${f.name} is compiled Lua bytecode, not source code. Only its source can be fixed.`,
        'bytecode');
    }
    if (problem === 'utf16') throw new FixInputError(utf16Message(f.name), 'utf16');
    const { text, encoding } = decodeText(bytes);
    const kit = isUiKit(f.name, text);
    const prior = files.find((x) => same(x.name, f.name));
    const priorKit = kept.find((k) => same(k, f.name));
    if (prior || priorKit) {
      if (prior ? prior.content === text : kit) continue;    // the same file picked again
      throw new FixInputError(`${prior?.name ?? priorKit} is attached already — files attached on their own have no `
        + `folder, so two named ${f.name} can't both be sent. Attach the resource as a .zip instead.`, 'duplicate');
    }
    if (kit) { kept.push(f.name); continue; }
    if (classifyPath(f.name, text) !== 'code') throw new FixInputError(minifiedMessage(f.name), 'not_code');
    files.push({ name: f.name, content: text, encoding });
  }
  if (!files.length) {
    throw new FixInputError('No code to fix there — attach the .lua, .js, .html, .css or .json files the error is in.',
      'no_files');
  }
  const codeBytes = checkSize(files, maxCodeBytes);
  const sorted = sortFiles(files);
  return { kind: 'files', label: filesLabel([...sorted.map((f) => f.name), ...kept]), files: sorted,
    otherFiles: kept.sort(), codeBytes, rootPrefix: '', zip: null };
}

// ─── The line count shown ───────────────────────────────────────────────────

const SHOWN_LINE_EXTENSIONS = ['.lua', '.js', '.html', '.htm'];
// Python's str.isspace() (what str.rstrip() strips) and str.splitlines()'s
// line boundaries — not JavaScript's trimEnd(), which strips a BOM and keeps
// \x1c-\x1f and \x85. tests/fix.test.mjs holds both to the sets
// backend/tests/fixtures/shown_lines.json lists, which the backend checks
// against Python itself.
const PY_TRAILING_SPACE_RE = /[\t\n\v\f\r\x1c-\x1f \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+$/;

/** Lines of Lua, JavaScript and HTML — the count the server's quote shows
 * (backend size_quote.shown_lines: content.rstrip().splitlines()). Shown only;
 * the price is made of tokens. */
export function shownLines(files: { name: string; content: string }[]): number {
  let total = 0;
  for (const f of files) {
    if (!SHOWN_LINE_EXTENSIONS.some((ext) => f.name.toLowerCase().endsWith(ext))) continue;
    const text = (f.content || '').replace(PY_TRAILING_SPACE_RE, '');
    if (text) total += text.split(LINE_BREAK_RE).length;
  }
  return total;
}

const HEADER_RE = /^(?:--|<!--|\/\*|\/\/)?[ \t]*===[ \t]*([^\s=](?:[^\n=]*[^\s=])?)[ \t]*===[^\n]*$/;
// '@my-res/client/main.lua:42' or 'nui://my-res/html/app.js:7' (the resource's
// name comes first), or a bare 'client/main.lua:42'.
const ERROR_FILE_RE = /(@|nui:\/\/)?([A-Za-z0-9_\-./[\]]+\.(?:lua|js|html?|css|json))\s*:\s*\d+/i;

/** Pasted code: '=== path ===' blocks (a whole resource), or one file — named
 * after the file the console error points at, else script.lua. */
export function parsePastedFiles(text: string, errorText = '', maxCodeBytes: number = FIX_MAX_CODE_BYTES): FixSource {
  const lines = text.replace(/\r\n/g, '\n').split('\n');
  const files: FixFile[] = [];
  let current: { name: string; body: string[] } | null = null;
  const flush = () => {
    if (current && current.body.join('\n').trim()) {
      files.push({ name: current.name, content: `${current.body.join('\n').replace(/^\n+|\n+$/g, '')}\n`, encoding: 'utf-8' });
    }
  };
  for (const line of lines) {
    const m = HEADER_RE.exec(line);
    if (m && /\.[A-Za-z0-9]{1,6}$/.test(m[1].trim())) {
      flush();
      current = { name: m[1].trim().replace(/^\.\//, ''), body: [] };
    } else if (current) {
      current.body.push(line);
    }
  }
  flush();
  if (!files.length && text.trim()) {
    const m = ERROR_FILE_RE.exec(errorText);
    const path = m ? m[2].replace(/^\/+/, '') : '';
    const guess = m?.[1] && path.includes('/') ? path.slice(path.indexOf('/') + 1) : path;
    files.push({ name: guess && isSafePath(guess) ? guess : 'script.lua', content: text, encoding: 'utf-8' });
  }
  if (files.some((f) => f.content.replace(/^﻿/, '').startsWith('FXAP'))) {
    throw new FixInputError(ESCROW_MESSAGE, 'escrow');
  }
  // A whole resource pasted with RP Forge's own stylesheet: left out, not refused.
  const kits = files.filter((f) => isUiKit(f.name, f.content)).map((f) => f.name);
  const code = files.filter((f) => !isUiKit(f.name, f.content));
  for (const f of code) {
    if (!isSafePath(f.name) || classifyPath(f.name, f.content) !== 'code') {
      throw new FixInputError(`${f.name} can't be sent to Fix — only .lua, .js, .html, .css and .json files.`,
        'not_code');
    }
  }
  if (!code.length) throw new FixInputError('Paste the code first.', 'no_files');
  const codeBytes = checkSize(code, maxCodeBytes);
  return { kind: 'paste', label: 'Pasted code', files: sortFiles(code), otherFiles: kits.filter(isSafePath), codeBytes,
    rootPrefix: '', zip: null };
}

// ─── Framework ──────────────────────────────────────────────────────────────

export type FixFramework = 'QBCore' | 'ESX' | 'Qbox' | 'Standalone';

const MANIFEST_SIGNALS: [FixFramework, RegExp][] = [
  ['Qbox', /['"]qbx_core['"]|@qbx_core\//],
  ['ESX', /['"]es_extended['"]|@es_extended\//],
  ['QBCore', /['"]qb-core['"]|@qb-core\//],
];
const CODE_SIGNALS: [FixFramework, RegExp][] = [
  ['Qbox', /\bexports\.qbx_core\b|\bexports\[\s*['"]qbx_core['"]\s*\]|\bQBX\.PlayerData\b/g],
  ['ESX', /\bexports\[\s*['"]es_extended['"]\s*\]|esx:getSharedObject|\bESX\.(?:GetPlayerFromId|GetPlayerData|RegisterServerCallback|TriggerServerCallback|ShowNotification|RegisterUsableItem|GetExtendedPlayers)\b|\bxPlayer\.(?:addAccountMoney|removeAccountMoney|getAccount|addInventoryItem|removeInventoryItem|job)\b/g],
  ['QBCore', /\bexports\[\s*['"]qb-core['"]\s*\]|\bQBCore\.(?:Functions|Shared|Commands|Player)\b|\bQBCore:(?:Client|Server):/g],
];

/** Mirror of backend fix_input.detect_framework: the manifest first, then
 * the code (most uses wins), else Standalone. */
export function detectFramework(files: { name: string; content: string }[]): { framework: FixFramework; reason: string } {
  const manifest = files.find((f) => MANIFEST_NAMES.has(f.name.toLowerCase()));
  if (manifest) {
    for (const [fw, re] of MANIFEST_SIGNALS) {
      const m = re.exec(manifest.content);
      if (m) return { framework: fw, reason: `${manifest.name} names ${m[0].replace(/['"]/g, '')}` };
    }
  }
  let best: { fw: FixFramework; count: number; where: string; what: string } | null = null;
  for (const [fw, re] of CODE_SIGNALS) {
    let count = 0;
    let first: { where: string; what: string } | null = null;
    for (const f of files) {
      if (extension(f.name) !== 'lua') continue;
      for (const m of f.content.matchAll(re)) {
        count += 1;
        if (!first) first = { where: f.name, what: m[0] };
      }
    }
    if (count && first && (!best || count > best.count)) best = { fw, count, ...first };
  }
  if (best) return { framework: best.fw, reason: `${best.where} uses ${best.what}` };
  return { framework: 'Standalone', reason: 'no framework found in fxmanifest.lua or the code' };
}

// ─── Price ──────────────────────────────────────────────────────────────────

export interface FixBracket { max_bytes: number; credits: number }

/** The fix price of `codeBytes` on `tier`, from GET /models/tiers (backend
 * model_tiers.FIX_TIERS); null when the tier has no fix or the code is over. */
export function fixPrice(tiers: Record<string, { fix?: FixBracket[] | null }> | null, tier: string,
  codeBytes: number): number | null {
  const brackets = tiers?.[tier]?.fix;
  if (!brackets?.length) return null;
  const hit = [...brackets].sort((a, b) => a.max_bytes - b.max_bytes).find((b) => codeBytes <= b.max_bytes);
  return hit ? hit.credits : null;
}

// ─── The fixed resource ─────────────────────────────────────────────────────

export async function zipBlob(zip: JSZip): Promise<Blob> {
  const bytes = await zip.generateAsync({ type: 'uint8array', compression: 'DEFLATE' });
  return new Blob([bytes as Uint8Array<ArrayBuffer>], { type: 'application/zip' });
}

// Python's str.splitlines(), which numbers the lines of the server's diffs.
const LINE_BREAK_RE = /\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/;
const HUNK_RE = /^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@/;

/** A file's lines as the server diffs them (fix_edits.split_conventions): no
 * BOM, CRLF read as LF. */
function diffLines(text: string): string[] {
  const lines = (text.startsWith('\ufeff') ? text.slice(1) : text).replace(/\r\n/g, '\n').split(LINE_BREAK_RE);
  if (lines[lines.length - 1] === '') lines.pop();
  return lines;
}

/** The lines a file had before its fix: the change's unified diff applied
 * backwards to the fixed file. Null when that can't be read back — a diff cut
 * short (the server caps them), or one that doesn't fit the file. */
function linesBeforeFix(fixed: string[], diff: string): string[] | null {
  const out: string[] = [];
  let at = 0;
  let inHunk = false;
  for (const line of diff ? diff.split('\n') : []) {
    const hunk = HUNK_RE.exec(line);
    if (hunk) {
      // '+c,0' is an empty range: the hunk sits after line c.
      const start = hunk[2] === '0' ? Number(hunk[1]) : Number(hunk[1]) - 1;
      if (start < at || start > fixed.length) return null;
      for (; at < start; at += 1) out.push(fixed[at]);
      inHunk = true;
    } else if (!inHunk) {
      continue;                                       // the --- / +++ header
    } else if (line[0] === ' ' || line[0] === '+') {
      if (fixed[at] !== line.slice(1)) return null;
      if (line[0] === ' ') out.push(line.slice(1));
      at += 1;
    } else if (line[0] === '-') {
      out.push(line.slice(1));
    } else {
      return null;                                    // '… (diff cut here)'
    }
  }
  return [...out, ...fixed.slice(at)];
}

/** The changed files whose copy in `source` isn't the one that was fixed —
 * another resource with the same file names, or this one edited since. The
 * full download replaces each changed file whole, so it would drop that copy's
 * own lines. A diff that can't be read back isn't judged. */
export function staleFixedFiles(source: FixSource, result: FixResultFiles): string[] {
  return result.changes.filter((c) => {
    if (c.status !== 'modified') return false;
    const mine = source.files.find((f) => f.name === c.name);
    const fixed = result.files.find((f) => f.name === c.name);
    if (!mine || !fixed) return false;
    const before = linesBeforeFix(diffLines(fixed.content), c.diff);
    const lines = diffLines(mine.content);
    return before !== null && (before.length !== lines.length || before.some((line, i) => line !== lines[i]));
  }).map((c) => c.name);
}

/** The fixed resource as a zip, rebuilt from the original: every entry the fix
 * didn't change is copied byte for byte (dates and permissions kept), changed
 * files are written in their own encoding, new files and the fix notes are
 * added inside the resource's folder. Throws FixInputError rather than hand
 * back a zip without part of the fix, or with the fix over a file it wasn't
 * made from: a changed file that isn't in the zip or is another version of it,
 * or a new one the zip already has. */
export async function assembleFixedZip(source: FixSource, result: FixResultFiles): Promise<Blob> {
  if (!source.zip) throw new Error('No original zip to rebuild from');
  const stale = staleFixedFiles(source, result);
  if (stale.length) {
    const one = stale.length === 1;
    throw new FixInputError(`${stale.join(', ')} in this zip ${one ? "isn't" : "aren't"} the version that was fixed, `
      + `so a full download would lose what is different in ${one ? 'it' : 'them'}. Use "Changed files only" instead.`,
      'zip_mismatch');
  }
  const original = await JSZip.loadAsync(await source.zip.arrayBuffer());
  const fixed = new Map(result.files.map((f) => [f.name, f]));
  const changed = new Set(result.changes.filter((c) => c.status === 'modified').map((c) => c.name));
  const added = result.changes.filter((c) => c.status === 'added').map((c) => c.name);
  const notes = result.notes_file || null;
  const out = new JSZip();
  const written = new Set<string>();
  for (const entry of Object.values(original.files)) {
    if (entry.dir) {
      out.folder(entry.name);
      continue;
    }
    const rel = entry.name.startsWith(source.rootPrefix) ? entry.name.slice(source.rootPrefix.length) : entry.name;
    const options = { binary: true, date: entry.date, unixPermissions: entry.unixPermissions,
      dosPermissions: entry.dosPermissions, comment: entry.comment, createFolders: false };
    const replacement = changed.has(rel) || rel === notes ? fixed.get(rel) : undefined;
    if (replacement) {
      out.file(entry.name, encodeText(replacement.content, replacement.encoding), options);
    } else {
      out.file(entry.name, await entry.async('uint8array'), options);
    }
    written.add(rel);
  }
  const missing = [...changed].filter((name) => !written.has(name));
  const taken = added.filter((name) => written.has(name));
  if (missing.length || taken.length) {
    throw new FixInputError(`The fixed ${[...missing, ...taken].join(', ')} doesn't line up with this zip, so `
      + 'a full download would miss part of the fix. Use "Changed files only" instead.', 'zip_mismatch');
  }
  for (const name of [...added, ...(notes ? [notes] : [])]) {
    const f = fixed.get(name);
    if (f && !written.has(name)) out.file(source.rootPrefix + name, encodeText(f.content, f.encoding));
  }
  return zipBlob(out);
}

/** Without the original zip (after a reload): the fixed code files and the
 * notes, in a folder — the assets stay where the user has them. */
export async function codeOnlyZip(result: FixResultFiles, folder: string): Promise<Blob> {
  const out = new JSZip();
  const dir = out.folder(folder)!;
  for (const f of result.files) dir.file(f.name, encodeText(f.content, f.encoding));
  return zipBlob(out);
}

// The zips users fixed in this tab, by the fix's generation id, so its card
// can rebuild the full resource. Gone after a reload: the card then asks for
// the zip again.
const sources = new Map<number, FixSource>();

export function rememberFixSource(generationId: number, source: FixSource): void {
  if (source.zip) sources.set(generationId, source);
}

export function fixSourceFor(generationId: number | null): FixSource | null {
  return generationId === null ? null : sources.get(generationId) ?? null;
}
