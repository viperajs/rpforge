import { apiFetch, streamSSE, type SSEEvent } from './api';
import { toBase64, type CheckResult, type TuneResult, type TuneRow } from './handling';

/** The Handling Tuner's calls (backend /handling/*). */

/** POST /handling/check — the free checks. Works signed out; nothing is kept. */
export function checkHandling(handling: Uint8Array, vehicles?: Uint8Array | null): Promise<CheckResult> {
  const body: Record<string, string> = { handling_b64: toBase64(handling) };
  if (vehicles) body.vehicles_b64 = toBase64(vehicles);
  return apiFetch<CheckResult>('/handling/check', { method: 'POST', body: JSON.stringify(body) });
}

/** POST /handling/tune — the paid tune, as a stream: `committed` once the
 * model's answer is in, then `done` (with the result) or `error`. A request
 * refused before the stream opens throws the ApiError. */
export function tuneHandling(body: Record<string, unknown>, onOpen?: () => void, signal?: AbortSignal): AsyncGenerator<SSEEvent> {
  return streamSSE('/handling/tune', body, onOpen, signal);
}

/** GET /handling/tunes — the signed-in account's delivered tunes, newest first. */
export function recentTunes(): Promise<TuneRow[]> {
  return apiFetch<TuneRow[]>('/handling/tunes?limit=10');
}

/** GET /handling/tunes/{id} — one of them, with its file. */
export function getTune(id: number): Promise<TuneRow & { credits_charged: number; result: TuneResult }> {
  return apiFetch(`/handling/tunes/${id}`);
}
