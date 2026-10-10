import type { SSEEvent } from './api';
import type { ChatMessage, StreamState } from './chat';

// How a chat turn ends on the page: the message its done/error event carries,
// and a turn whose stream was lost before that event. Pure, so node's test
// runner covers it (tests/turn.test.mjs).

const PLAN_LOST = 'Connection lost — no credits were charged.';

/** What to say when the thread can't be re-read either: a paid turn may
 * still be finishing on the server (its code was written before the
 * connection went), or it was cancelled and refunded. */
export function lostNotice(paid: boolean): string {
  return paid
    ? 'Connection lost. If the code had already been written, it still finishes and shows up in this chat; '
      + 'otherwise nothing was charged.'
    : PLAN_LOST;
}

/** The note to put under a lost turn once the thread has been re-read from
 * the server, or null when the server has already written the turn's own
 * message: a build's placeholder (still finishing there — the page's poll
 * brings the outcome), its result, or the server's failure or "cancelled"
 * text. That message is the accurate one; until 2026-10-09 the page put a
 * second, local "Connection lost…" bubble under it.
 *
 * `knownIds`: the thread's message ids before the turn. A paid turn the
 * server has nothing for never reached it — its placeholder is written
 * before the stream opens — so nothing was charged. A plan whose client left
 * gets the server's own "cancelled" note once the server sees it go (until
 * 2026-10-10 none at all); a re-read before that has no note yet. */
export function turnNotice(thread: ChatMessage[], knownIds: ReadonlySet<number>,
  turn: { paid: boolean }): string | null {
  if (thread.some((m) => m.role === 'assistant' && m.id > 0 && !knownIds.has(m.id))) return null;
  return turn.paid ? 'Connection lost before the server got this. Nothing was charged — send it again.' : PLAN_LOST;
}

/** The server's own message for a turn, from its done/error event: the
 * build, fix, conversion or plan it saved in the thread, or its failure text.
 * A done event that carries it leaves `result` out (main.py), so when the
 * thread can't be re-read after the turn (a dropped connection, a 429, a
 * restart) this is the only copy the page has: until 2026-10-10 it dropped
 * it, and a delivered, charged build showed up only after a reload. */
export function turnMessage(evt: SSEEvent | null): ChatMessage | null {
  return (evt?.chat_message as ChatMessage | undefined) ?? null;
}

/** `thread` with the turn's own message after it, unless the thread already
 * holds it (the same message, or a build of the same generation). */
export function withTurnMessage(thread: ChatMessage[], own: ChatMessage | null): ChatMessage[] {
  if (!own || thread.some((m) => m.id === own.id
    || (own.generation_id != null && m.generation_id === own.generation_id))) return thread;
  return [...thread, own];
}

/** What the thread's end looks like: MessageList scrolls to the end whenever
 * this changes — a message added, the last one replaced, the live row's text
 * or files growing. A turn the server refused before its stream opened has no
 * row there, so the re-read thread plus the error notice takes the place of
 * the page's own bubble for the turn: the count stays the same, and until
 * 2026-10-10, when the count was the key, the notice stayed half under the
 * composer. A re-read of an unchanged thread keeps the key. */
export function scrollKey(messages: ChatMessage[], stream: StreamState | null): string {
  return `${messages.length} ${messages[messages.length - 1]?.id ?? '-'} `
    + `${stream?.text.length ?? '-'} ${stream?.files.length ?? '-'}`;
}

/** Whether to delete the conversation a new chat's first turn created. The
 * page creates it before sending the turn; when the server refused the turn
 * before its stream opened (`refused`: a 402, a 409, a plan's 429, a 400) and
 * the re-read `thread` is empty, it wrote nothing there and the chat is only
 * an empty "New chat" row — until 2026-10-10 one stayed in the history for
 * every refused first turn. Never a chat the user opened, nor a lost stream
 * (the server may have the turn), nor one the server wrote a message in. */
export function discardRefusedChat(turn: { created: boolean; refused: boolean }, thread: ChatMessage[]): boolean {
  return turn.created && turn.refused && thread.length === 0;
}

// Turns on the user's own resource.
const OWN_CODE_ACTIONS = new Set(['fix', 'convert']);

/** What a failed turn records in the admin visit journey (lib/presence.ts
 * trackEvent: fixed labels and our own messages, never user content). A fix
 * or a conversion works on the user's own resource and its failures name that
 * resource's files: a refusal (`code`, the server's error code) is logged by
 * its code, a failed run by our own sentence, without the files listed after
 * its dash or the AI's diagnosis of the code in its brackets. */
export function failureLog(label: string, action: string, message: string, code?: string): string {
  if (!OWN_CODE_ACTIONS.has(action)) return `${label} failed: ${message}`;
  return `${label} failed: ${code ?? message.split(/ — | \(/)[0].replace(/[.\s]+$/, '')}`;
}

/** The end of a turn: re-read the thread, then the balance, also when the
 * thread can't be re-read. A build left while its code was still being
 * written is cancelled and refunded once the server sees the client go, and
 * the server refunds before it writes "cancelled" (main._sse_response's
 * abandon): a balance read after a thread that shows the outcome sees it.
 * Until 2026-10-10 the page read the balance the moment its stream broke,
 * before the refund, and nothing read it again (the poll only runs while a
 * placeholder is on screen): the navbar kept the held balance under "No
 * credits were charged". */
export async function settleTurn(rereadThread: () => Promise<void>, rereadBalance: () => void): Promise<void> {
  try { await rereadThread(); } catch { /* the page keeps what it shows */ }
  rereadBalance();
}
