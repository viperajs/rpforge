import JSZip from 'jszip';
import { apiFetch, streamSSE, type SSEEvent } from './api';

/** ScriptForge chat client (2026-09-26). The server is the source of truth for
 * every thread; the page reloads a conversation after each stream ends. */

export type ChatAction = 'plan' | 'build' | 'convert';

export interface ChatFile { name: string; language: string; content: string }

export interface ChatMessage {
  id: number;
  role: 'user' | 'assistant';
  kind: 'text' | 'plan' | 'build' | 'convert' | 'error';
  content: string;
  generation_id: number | null;
  created_at: string;
  files?: ChatFile[];
  title?: string | null;
  credits_charged?: number;
}

export interface ConversationSummary {
  id: number;
  title: string;
  framework: string;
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
  framework: string;
  model: string;
}

/** What the page shows while a stream is open. */
export interface StreamState {
  kind: ChatAction;
  text: string;
  files: string[];
}

export const listConversations = () => apiFetch<ConversationSummary[]>('/chat/conversations');

export const createConversation = (framework: string, model: string) =>
  apiFetch<ConversationSummary>('/chat/conversations', {
    method: 'POST',
    body: JSON.stringify({ framework, model }),
  });

export const getConversation = (id: number) => apiFetch<ConversationDetail>(`/chat/conversations/${id}`);

export const renameConversation = (id: number, title: string) =>
  apiFetch<ConversationSummary>(`/chat/conversations/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ title }),
  });

export const deleteConversation = (id: number) =>
  apiFetch<{ deleted: boolean }>(`/chat/conversations/${id}`, { method: 'DELETE' });

export function sendMessage(id: number, body: SendBody): AsyncGenerator<SSEEvent> {
  return streamSSE(`/chat/conversations/${id}/message`, body);
}

export type DayGroup = 'today' | 'yesterday' | 'earlier';

export function groupByDay(
  convs: ConversationSummary[],
  now: Date = new Date(),
): { key: DayGroup; items: ConversationSummary[] }[] {
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startYesterday = startToday - 86_400_000;
  const buckets: Record<DayGroup, ConversationSummary[]> = { today: [], yesterday: [], earlier: [] };
  for (const c of convs) {
    const ts = new Date(c.updated_at).getTime();
    buckets[ts >= startToday ? 'today' : ts >= startYesterday ? 'yesterday' : 'earlier'].push(c);
  }
  return (['today', 'yesterday', 'earlier'] as DayGroup[])
    .filter((k) => buckets[k].length > 0)
    .map((k) => ({ key: k, items: buckets[k] }));
}

// Same whitelist as backend zip_extract.ALLOWED_EXTENSIONS. The zip is unpacked
// here and sent as '=== filename ===' text through the normal convert stream —
// the server never receives the archive itself.
const ZIP_ALLOWED_EXT = new Set(['lua', 'html', 'css', 'js', 'json', 'md', 'sql', 'cfg']);

// Keep a whole-resource paste well under what a single Advanced-tier Claude
// call can usefully convert in one go — the Composer refuses to attach more
// than this and tells the user why, rather than sending it and letting the
// model truncate.
export const MAX_CONVERT_CHARS = 250000;

export async function zipToBlocks(file: File): Promise<{ code: string; count: number; tooLarge: boolean }> {
  const zip = await JSZip.loadAsync(file);
  const entries = Object.values(zip.files).filter((f) => {
    if (f.dir || f.name.startsWith('__MACOSX/')) return false;
    const ext = (f.name.split('.').pop() || '').toLowerCase();
    return ZIP_ALLOWED_EXT.has(ext);
  });
  const blocks: string[] = [];
  for (const f of entries) blocks.push(`=== ${f.name} ===\n${await f.async('string')}`);
  const code = blocks.join('\n\n');
  return { code, count: blocks.length, tooLarge: code.length > MAX_CONVERT_CHARS };
}

// Mirrors ai_generator._FILE_BLOCK_RE closely enough for a price preview; the
// backend decides the real tier.
const FILE_HEADER_RE = /^(?:--|<!--|\/\*|\/\/)?\s*===\s*[^\n=]+\s*===/gm;

export function countFileBlocks(text: string): number {
  return (text.match(FILE_HEADER_RE) || []).length;
}

/** A message that exists only in the browser (optimistic user text, or an
 * error the server never saw). Negative ids never collide with real ones. */
export function localMessage(role: ChatMessage['role'], kind: ChatMessage['kind'], content: string): ChatMessage {
  return { id: -Date.now() - Math.floor(Math.random() * 1000), role, kind, content, generation_id: null,
    created_at: new Date().toISOString() };
}
