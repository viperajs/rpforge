import { useCallback, useEffect, useRef, useState } from 'react';
import type { SSEEvent } from './api';
import { localMessage, sendMessage, type ChatMessage, type SendBody } from './chat';

export interface Live { text: string; files: string[]; written: boolean }

/** What a streaming plan/build/convert shows while it runs. Text is buffered
 * and applied once per frame — one state update per chunk re-rendered the
 * page hundreds of times a second. `markWritten`: the server said the code is
 * written (its `committed` event). */
export function useLiveStream() {
  const [live, setLive] = useState<Live>({ text: '', files: [], written: false });
  const pending = useRef<Omit<Live, 'written'>>({ text: '', files: [] });
  const frame = useRef<number | null>(null);
  // Everything streamed in the current turn, readable right after it ends.
  const streamed = useRef('');

  const flush = useCallback(() => {
    frame.current = null;
    const { text, files } = pending.current;
    if (!text && !files.length) return;
    pending.current = { text: '', files: [] };
    setLive((s) => ({ ...s, text: s.text + text, files: [...s.files, ...files] }));
  }, []);

  const queue = useCallback((text: string, file?: string) => {
    streamed.current += text;
    pending.current.text += text;
    if (file) pending.current.files.push(file);
    if (frame.current === null) frame.current = requestAnimationFrame(flush);
  }, [flush]);

  const reset = useCallback(() => {
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    frame.current = null;
    pending.current = { text: '', files: [] };
    streamed.current = '';
    setLive({ text: '', files: [], written: false });
  }, []);

  const markWritten = useCallback(() => setLive((s) => ({ ...s, written: true })), []);

  useEffect(() => () => { if (frame.current !== null) cancelAnimationFrame(frame.current); }, []);

  return { live, queue, reset, markWritten, streamed };
}

/** Streams one chat turn into `queue`. Resolves with the terminal event (done
 * or error), or null when the stream ended without one. A request refused
 * before streaming (402, 409, 429…) throws the ApiError; `onOpen` runs once
 * the server has taken the turn (streamSSE), `onWritten` once its code is
 * written (the commit point: leaving no longer cancels it). */
export async function streamTurn(
  conversationId: number, body: SendBody, queue: (text: string, file?: string) => void, onOpen?: () => void,
  onWritten?: () => void,
): Promise<SSEEvent | null> {
  let terminal: SSEEvent | null = null;
  for await (const evt of sendMessage(conversationId, body, onOpen)) {
    if (evt.type === 'chunk') queue(evt.text);
    else if (evt.type === 'file_start') queue('', evt.name);
    else if (evt.type === 'committed') onWritten?.();
    else if (evt.type === 'done' || evt.type === 'error') terminal = evt;
  }
  return terminal;
}

/** The finished build/convert from its done event: the saved chat message, or
 * — when that couldn't be saved — the result the event carries itself. */
export function messageFromDone(evt: SSEEvent): ChatMessage | null {
  if (evt.chat_message?.files?.length) return evt.chat_message as ChatMessage;
  const files = evt.result?.files;
  if (!Array.isArray(files) || !files.length || typeof evt.generation_id !== 'number') return null;
  const r = evt.result;
  const kind = r.kind === 'fix' ? 'fix' : r.to_framework ? 'convert' : 'build';
  return {
    ...localMessage('assistant', kind, ''),
    generation_id: evt.generation_id,
    files,
    title: r.title ?? null,
    framework: r.to_framework ?? r.framework ?? null,
    verification: r.verification,
    ...(kind === 'fix' ? {
      fix: { summary: r.summary ?? null, changes: r.changes ?? null, unchanged_count: r.unchanged_count ?? null,
        other_files_count: r.other_files_count ?? null, source_name: r.source_name ?? null,
        notes_file: r.notes_file ?? null },
    } : {}),
  };
}
