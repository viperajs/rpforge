import type { SSEEvent } from './api';
import type { ChatAction, ChatMessage, StreamState } from './chat';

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
    + `${stream?.text.length ?? '-'} ${stream?.files.length ?? '-'} ${stream?.written ?? '-'}`;
}

const WRITING: Record<ChatAction, string> = {
  plan: 'Writing a plan…', build: 'Generating your script…', fix: 'Finding the problem and fixing it…',
  convert: 'Converting…',
};
const CHECKING: Record<Exclude<ChatAction, 'plan'>, string> = {
  build: 'Checking your script…', fix: 'Checking the fix…', convert: 'Checking the conversion…',
};

/** What the live row says while a turn streams (MessageList): its label, the
 * note under a paid turn, and how many of its files are written. A paid
 * turn's code is written once the server's `committed` event arrives
 * (main._sse_response's commit point): from then on it is being checked on
 * the server. Until 2026-10-10 the page never knew: the row said "Generating
 * your script…" through the checks and the correction retry, kept the last
 * file "being written", and left the user to guess which half of its note
 * applied.
 *
 * Since 2026-11-30 a paid turn is a job of the server's own (backend
 * generation_jobs): closing the tab ends nothing, on either side of the
 * commit point — until then a tab closed while the code was being written
 * cancelled it. What cancels it is Stop, while the code is still being
 * written; the note says both. */
export function streamStatus(stream: StreamState): { label: string; note: string; filesDone: number } {
  const { kind, files, written } = stream;
  if (kind === 'plan') return { label: WRITING.plan, note: '', filesDone: 0 };
  const fix = kind === 'fix';
  if (written) {
    return {
      label: CHECKING[kind],
      note: (fix
        ? 'The fix is written. The fixed resource is being checked now; if a check fails, the fix is corrected once. '
        : 'The code is written. The files are being checked now; if a check fails, the draft is corrected once. ')
        + 'You can keep using the site or close this tab: the checks finish on the server, the result is saved '
        + 'in this chat, and it\'s charged only if it\'s delivered.',
      filesDone: files.length,
    };
  }
  return {
    label: WRITING[kind],
    note: (fix
      ? 'The fixed resource is checked automatically when it\'s done; if a check fails, the fix is corrected '
        + 'once — and a fix that still fails isn\'t charged. '
      : 'The files are checked automatically when they\'re done; if a check fails, the draft is corrected once. ')
      + 'You can keep using the site or close this tab: it keeps running on the server, and the result is saved '
      + `in this chat. Stop cancels it while ${fix ? 'the fix' : 'the code'} is still being written, and nothing is `
      + 'charged.',
    filesDone: Math.max(files.length - 1, 0),
  };
}

/** Whether the live row offers Stop: a paid turn whose code is not written
 * yet. After the commit point it finishes on the server whatever the page
 * does, and a plan is free and short. */
export function canStop(stream: StreamState | null): boolean {
  return !!stream && stream.kind !== 'plan' && !stream.written;
}

/** The paid turn still running in a thread the page has just read — started
 * in another tab, before a reload, or on a connection that dropped: what its
 * placeholder says it is, so the page can come back to it (lib/chat.ts
 * followRun). Null when nothing is running there. */
export function runningAction(messages: ChatMessage[]): Exclude<ChatAction, 'plan'> | null {
  const pending = [...messages].reverse().find((m) => m.kind === 'pending');
  if (!pending) return null;
  return pending.content === 'convert' || pending.content === 'fix' ? pending.content : 'build';
}

/** The thread as it is drawn while a run is shown live: without that run's
 * "still running" placeholder, which the live row replaces. */
export function withoutPlaceholder(messages: ChatMessage[], live: boolean): ChatMessage[] {
  return live ? messages.filter((m) => m.kind !== 'pending') : messages;
}

/** What Stop says when the server did not stop the run: its code was already
 * written (409 `already_written`), or it had just ended. */
export function stopRefusal(code: string | undefined): string {
  return code === 'already_written'
    ? 'Its code is already written: the checks finish on the server, and it is charged only if it is delivered.'
    : 'It has already finished.';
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

/** What a turn's stream does to the page while it runs. */
export interface TurnHandlers {
  /** Text the model wrote. */
  chunk: (text: string) => void;
  /** A file it started. */
  file: (name: string) => void;
  /** The code is written (the commit point): leaving no longer cancels it. */
  written?: () => void;
  /** The model's call was refused and is sent once more (backend
   * ai_generator.REFUSAL_NOTE): what was streamed so far is no draft of
   * anything, and the answer starts again. */
  restart?: () => void;
}

/** Reads one turn's events. Resolves with its terminal event (done or error),
 * or null when the stream ended without one. */
export async function readTurn(events: AsyncIterable<SSEEvent>, on: TurnHandlers): Promise<SSEEvent | null> {
  let terminal: SSEEvent | null = null;
  for await (const evt of events) {
    if (evt.type === 'chunk') on.chunk(evt.text);
    else if (evt.type === 'file_start') on.file(evt.name);
    else if (evt.type === 'committed') on.written?.();
    else if (evt.type === 'restart') on.restart?.();
    else if (evt.type === 'done' || evt.type === 'error') terminal = evt;
  }
  return terminal;
}
