import JSZip from 'jszip';
import { EntryTooLarge, readEntry } from './zipRead.ts';
import { apiFetch, streamSSE, type SSEEvent } from './api.ts';
import type { VerificationReport } from './verification';
import type { GenerationFeedback } from './feedback';
import type { FixChange } from './fix';
import type { Screenshot } from './imageApi';
import type { GuidedQuestions } from './guided';

/** ScriptForge chat client (2026-09-26). The server is the source of truth for
 * every thread; the page reloads a conversation after each stream ends. */

export type ChatAction = 'plan' | 'build' | 'convert' | 'fix';

export interface ChatFile { name: string; language: string; content: string; encoding?: string }

/** A Fix my script request as the thread shows it (message kind fix_request). */
export interface FixRequestInfo {
  source: string;
  error: string;
  note: string;
  framework: string;
  files: number;
  other_files: number;
  code_bytes: number;
}

/** A finished fix (message kind fix): the summary, the per-file diffs and
 * what was left as it was. Its files are the whole fixed code. */
export interface FixInfo {
  summary: { wrong: string[]; changed: string[] } | null;
  changes: FixChange[] | null;
  unchanged_count: number | null;
  other_files_count: number | null;
  source_name: string | null;
  notes_file: string | null;
}

export interface ChatMessage {
  id: number;
  role: 'user' | 'assistant';
  /** `pending` = a paid build/convert still streaming (possibly started in
   * another tab, or before the page was left). */
  kind: 'text' | 'plan' | 'build' | 'convert' | 'fix' | 'fix_request' | 'error' | 'pending' | 'questions';
  content: string;
  generation_id: number | null;
  created_at: string;
  files?: ChatFile[];
  title?: string | null;
  /** plan: the framework its text commits to (building it in another one is
   * refused). build/convert: the framework the resource targets. */
  framework?: string | null;
  /** The folder name the README's `ensure` line and Deploy to Server use. */
  resource_name?: string;
  credits_charged?: number;
  /** build/convert: the automated checks (absent on older generations). */
  verification?: VerificationReport;
  /** build: a request too big for one generation — a core first version, or
   * written in this many parts — and what it left for later changes. */
  core?: boolean;
  parts?: number;
  left_out?: string;
  /** Messages with files: the UI Preview version they are (1 = as generated). */
  ui_version?: number;
  /** Messages with files: the user's own rating of that resource, null if
   * not rated yet. */
  feedback?: GenerationFeedback | null;
  /** fix: what was wrong, what changed, the diffs. */
  fix?: FixInfo;
  /** fix_request: the user's fix request. */
  fix_request?: FixRequestInfo;
  /** User messages: the screenshots sent with it (kept 24 h). */
  images?: Screenshot[];
  /** questions: what the Plan step asks before a vague first plan (lib/guided.ts). */
  questions?: GuidedQuestions;
}

export interface ConversationSummary {
  id: number;
  title: string;
  framework: string;
  /** The game the chat builds for; absent for GTA V (lib/platform.ts). */
  platform?: string;
  tier: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ChatMessage[];
}

export interface SendBody {
  action: ChatAction;
  text?: string;
  code?: string;
  from_framework?: string;
  /** One of the two (lib/platform.ts turnTarget): the framework of a FiveM
   * turn, or the platform of a turn for another game. */
  framework?: string;
  platform?: string;
  model: string;
  /** The price the button showed — the server refuses a different one. */
  expected_credits?: number;
  /** build: start over from the plan instead of editing the last build. */
  fresh?: boolean;
  /** build: the plan as the user edited it. plan: the plan as it stands in
   * the editor, which `text` revises. */
  plan?: string;
  /** plan/build: screenshots uploaded to /uploads/images. */
  image_ids?: number[];
  /** build: a way of the too_large_to_build offer (lib/sizeWarning.ts) — in
   * parts, at the price the offer showed, or a core first version. */
  confirm_large?: boolean;
  core?: boolean;
  /** convert/fix/build with screenshots: the size quote's price, above the
   * tier's own, was shown and confirmed (lib/quote.ts). */
  confirm_quote?: boolean;
  /** convert: only this part of the resource ("convert in parts"). */
  part?: string;
  /** fix: the resource's code files, its other files' names, the console
   * error and where the code came from. */
  files?: { name: string; content: string; encoding: string }[];
  other_files?: string[];
  error_text?: string;
  source_name?: string;
  /** plan: the answers to the Plan step's questions, per question id. */
  answers?: Record<string, string>;
  /** plan: the questions card's "Plan anyway" (accounts that bought credits). */
  skip_questions?: boolean;
}

/** What the page shows while a stream is open. `written`: the server said
 * the code is written (its `committed` event) — leaving no longer cancels. */
export interface StreamState {
  kind: ChatAction;
  text: string;
  files: string[];
  written: boolean;
}

/** The server returns at most this many per page. */
export const CONVERSATIONS_PAGE = 100;

/** Newest first. `q` searches titles (server-side, own chats only). */
export const listConversations = (offset = 0, q = '') =>
  apiFetch<ConversationSummary[]>(`/chat/conversations?limit=${CONVERSATIONS_PAGE}&offset=${offset}${
    q.trim() ? `&q=${encodeURIComponent(q.trim())}` : ''}`);

/** `framework` null: a chat for another game than GTA V — its first turn says which. */
export const createConversation = (framework: string | null, model: string) =>
  apiFetch<ConversationSummary>('/chat/conversations', {
    method: 'POST',
    body: JSON.stringify({ ...(framework === null ? {} : { framework }), model }),
  });

export const getConversation = (id: number) => apiFetch<ConversationDetail>(`/chat/conversations/${id}`);

export const renameConversation = (id: number, title: string) =>
  apiFetch<ConversationSummary>(`/chat/conversations/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ title }),
  });

export const deleteConversation = (id: number) =>
  apiFetch<{ deleted: boolean }>(`/chat/conversations/${id}`, { method: 'DELETE' });

export function sendMessage(id: number, body: SendBody, onOpen?: () => void): AsyncGenerator<SSEEvent> {
  return streamSSE(`/chat/conversations/${id}/message`, body, onOpen);
}

/** Come back to the run in flight in this chat: its events from the start,
 * then the live ones. A chat run is a job of the server's own (backend
 * generation_jobs): a reload, another tab or a dropped connection picks it up
 * where it is, and leaving again ends nothing. Rejects with a 404
 * (`not_running`) when nothing runs here in the process that answered — it
 * ended, or another instance has it — and the thread is re-read instead. */
export function followRun(id: number, signal?: AbortSignal): AsyncGenerator<SSEEvent> {
  return streamSSE(`/chat/conversations/${id}/stream`, undefined, undefined, signal);
}

/** Stop the run in this chat: cancelled and refunded while its code is still
 * being written; a 409 `already_written` once it is — it finishes then. */
export const stopRun = (id: number) =>
  apiFetch<{ stopped: boolean }>(`/chat/conversations/${id}/stop`, { method: 'POST' });

export type DayGroup = 'Today' | 'Yesterday' | 'Earlier';

export function groupByDay(
  convs: ConversationSummary[],
  now: Date = new Date(),
): { key: DayGroup; items: ConversationSummary[] }[] {
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startYesterday = startToday - 86_400_000;
  const buckets: Record<DayGroup, ConversationSummary[]> = { Today: [], Yesterday: [], Earlier: [] };
  for (const c of convs) {
    const ts = new Date(c.updated_at).getTime();
    buckets[ts >= startToday ? 'Today' : ts >= startYesterday ? 'Yesterday' : 'Earlier'].push(c);
  }
  return (['Today', 'Yesterday', 'Earlier'] as DayGroup[])
    .filter((k) => buckets[k].length > 0)
    .map((k) => ({ key: k, items: buckets[k] }));
}

// Same rules as backend zip_extract.extract_zip_files: skip OS/VCS junk,
// whitelist extensions, drop unsafe paths. The zip is unpacked here and sent
// as '=== filename ===' text through the normal convert stream — the server
// never receives the archive itself.
const ZIP_ALLOWED_EXT = new Set(['lua', 'html', 'css', 'js', 'json', 'md', 'sql', 'cfg']);
const ZIP_SKIP_PREFIXES = ['__MACOSX/', '.git/'];
const ZIP_SKIP_NAMES = new Set(['.DS_Store']);
const MANIFEST_NAMES = new Set(['fxmanifest.lua', '__resource.lua']);

// Keep a whole-resource paste well under what a single model
// call can usefully convert in one go — the Composer refuses to attach more
// than this and tells the user why, rather than sending it and letting the
// model truncate. The ceiling of backend abuse_config.CAP_CONVERT_CHARS
// (main.MAX_CONVERT_CHARS); the cap in force comes from GET /limits
// (lib/limits.ts convert_chars).
export const MAX_CONVERT_CHARS = 250000;

const baseName = (name: string) => name.slice(name.lastIndexOf('/') + 1);
const extension = (name: string) => (name.includes('.') ? name.slice(name.lastIndexOf('.') + 1).toLowerCase() : '');

function isSafePath(name: string): boolean {
  if (!name || name.startsWith('/') || name.includes('\\') || name.includes(':')) return false;
  return name.split('/').every((seg) => seg !== '.' && seg !== '..');
}

/** The folder wrapping the resource inside a zip — a mirror of backend
 * zip_extract.resource_root_prefix. Finder, Explorer and GitHub all wrap a
 * resource in its own folder; unstripped, 'qb-lab/fxmanifest.lua' hides the
 * manifest from every check that looks for 'fxmanifest.lua', and the download
 * and deploy end up one folder too deep. The manifest's folder is the root;
 * without one, a single top-level folder is stripped only when every file is
 * inside it (a root resource's own html/ folder must survive). */
export function resourceRootPrefix(names: string[]): string {
  const manifests = names.filter((n) => MANIFEST_NAMES.has(baseName(n).toLowerCase()));
  if (manifests.length === 1 && manifests[0].includes('/')) {
    const prefix = manifests[0].slice(0, manifests[0].lastIndexOf('/') + 1);
    return names.every((n) => n.startsWith(prefix)) ? prefix : '';
  }
  if (manifests.length) return '';
  const firsts = new Set(names.map((n) => n.split('/')[0]));
  return names.length > 0 && names.every((n) => n.includes('/')) && firsts.size === 1
    ? `${[...firsts][0]}/`
    : '';
}

/** A zip picked for conversion: at most this big, and no file in it may
 * unpack past CONVERT_ENTRY_MAX_BYTES (backend zip_extract's per-file cap).
 * Reading stops as soon as the text is over MAX_CONVERT_CHARS — until
 * 2026-11-09 every entry was inflated whole first, and a zip bomb killed the
 * tab. */
export const CONVERT_MAX_ZIP_BYTES = 20 * 1024 * 1024;
export const CONVERT_ENTRY_MAX_BYTES = 1024 * 1024;

export async function zipToBlocks(file: Blob, maxChars: number = MAX_CONVERT_CHARS):
  Promise<{ code: string; count: number; tooLarge: boolean }> {
  if (file.size > CONVERT_MAX_ZIP_BYTES) return { code: '', count: 0, tooLarge: true };
  const zip = await JSZip.loadAsync(await file.arrayBuffer());
  const entries = Object.values(zip.files).filter((f) => !f.dir
    && !ZIP_SKIP_PREFIXES.some((p) => f.name.startsWith(p))
    && !ZIP_SKIP_NAMES.has(baseName(f.name)));
  const prefix = resourceRootPrefix(entries.map((f) => f.name));
  const files = entries
    .filter((f) => isSafePath(f.name) && ZIP_ALLOWED_EXT.has(extension(f.name)))
    .map((f) => ({ entry: f, name: f.name.slice(prefix.length) }))
    .sort((a, b) => {
      const am = a.name.toLowerCase() === 'fxmanifest.lua' ? 0 : 1;
      const bm = b.name.toLowerCase() === 'fxmanifest.lua' ? 0 : 1;
      return am - bm || a.name.toLowerCase().localeCompare(b.name.toLowerCase());
    });
  const blocks: string[] = [];
  const decoder = new TextDecoder('utf-8', { ignoreBOM: true });
  let chars = 0;
  for (const { entry, name } of files) {
    let bytes: Uint8Array;
    try {
      bytes = await readEntry(entry, CONVERT_ENTRY_MAX_BYTES);
    } catch (e) {
      if (e instanceof EntryTooLarge) return { code: '', count: files.length, tooLarge: true };
      throw e;
    }
    const block = `=== ${name} ===\n${decoder.decode(bytes)}`;
    blocks.push(block);
    chars += block.length + 2;
    if (chars - 2 > maxChars) return { code: '', count: files.length, tooLarge: true };
  }
  const code = blocks.join('\n\n');
  return { code, count: blocks.length, tooLarge: code.length > maxChars };
}

export { convertTier, countFileBlocks } from './convertBlocks.ts';

/** A message that exists only in the browser (optimistic user text, or an
 * error the server never saw). Negative ids never collide with real ones. */
export function localMessage(role: ChatMessage['role'], kind: ChatMessage['kind'], content: string): ChatMessage {
  return { id: -Date.now() - Math.floor(Math.random() * 1000), role, kind, content, generation_id: null,
    created_at: new Date().toISOString() };
}
