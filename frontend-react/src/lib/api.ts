import { signsOutOnBan } from './antiFarming.ts';

// `?.`: node's test runner imports this file without Vite's env.
export const API_BASE =
  (import.meta.env?.VITE_API_URL as string | undefined) ?? 'http://localhost:8000';

/**
 * The API is hosted on a platform that spins the instance down when idle, so
 * the first request after a quiet spell can take 20-30 s while it boots.
 *
 * bootstrapApi() moves that wait off the critical path: it preconnects to the
 * API origin and fires a dependency-free /health request as early as possible,
 * so the instance is already waking while the visitor reads the page or types.
 */
let lastWarmUp = 0;
const WARM_UP_THROTTLE_MS = 60_000;

export function warmUpApi(): void {
  const now = Date.now();
  if (now - lastWarmUp < WARM_UP_THROTTLE_MS) return;
  lastWarmUp = now;
  void fetch(`${API_BASE}/health`, { cache: 'no-store' }).catch(() => {
    /* best effort — a failed warm-up must never surface to the user */
  });
}

export function bootstrapApi(): void {
  try {
    const link = document.createElement('link');
    link.rel = 'preconnect';
    link.href = new URL(API_BASE).origin;
    link.crossOrigin = 'anonymous';
    document.head.appendChild(link);
  } catch {
    /* ignore — malformed API_BASE only costs us the head start */
  }
  warmUpApi();
}

export class ApiError extends Error {
  status: number;
  body: any;
  constructor(message: string, status: number, body: any) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

function loginToken(): string | null {
  try {
    return localStorage.getItem('rpforge_token');
  } catch {
    return null; // storage is unavailable: signed out
  }
}

function authHeaders(token: string | null = loginToken()): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

/** FastAPI's own 422 lists what the request's schema refused, each item with
 * the input it refused: its sentences only. The whole list once became the
 * message, an edited plan and all, shown as a chat turn's error and logged as
 * its label. */
function validationMessage(detail: any[]): string {
  const why = detail
    .filter((d) => typeof d?.msg === 'string')
    .map((d) => {
      const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : null;
      return typeof field === 'string' && field !== 'body' ? `${d.msg} (${field})` : d.msg;
    });
  return why.length ? `The request was refused: ${why.join('; ')}.` : '';
}

// Called when a request sent as the signed-in account answers that the
// account is banned (a 403 `banned` from every signed-in route): App's
// BannedWatcher signs the visitor out and says so (antiFarming.signsOutOnBan).
const bannedListeners = new Set<() => void>();

export function onAccountBanned(listener: () => void): () => void {
  bannedListeners.add(listener);
  return () => { bannedListeners.delete(listener); };
}

async function handleResponse<T>(res: Response, path = '', sentToken: string | null = null): Promise<T> {
  let body: any = null;
  try {
    body = await res.json();
  } catch {
    /* empty body — fine */
  }

  if (!res.ok) {
    if (signsOutOnBan(path, res.status, body, sentToken, loginToken())) bannedListeners.forEach((listener) => listener());
    const message =
      (Array.isArray(body?.detail) && validationMessage(body.detail)) ||
      (body && (body.detail?.message || body.detail)) ||
      body?.message ||
      `Request failed (${res.status})`;
    throw new ApiError(
      typeof message === 'string' ? message : JSON.stringify(message),
      res.status,
      body,
    );
  }
  return body as T;
}

export async function apiFetch<T = any>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const token = loginToken();
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders(token),
      ...(init.headers || {}),
    },
  });
  return handleResponse<T>(res, path, token);
}

/** Like apiFetch, but for multipart/form-data bodies (e.g. a zip upload) — no
 * Content-Type header is set so the browser fills in the multipart boundary. */
export async function apiFetchForm<T = any>(path: string, formData: FormData): Promise<T> {
  const token = loginToken();
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: { ...authHeaders(token) },
    body: formData,
  });
  return handleResponse<T>(res, path, token);
}

/** One event from an SSE stream endpoint — `type` plus whatever fields that
 * event carries (chunk: text; file_start: name/index/total; committed: none,
 * the code is written; restart: none, the model's answer starts again and
 * what was streamed is to go; done: generation_id/result; error: message). */
export interface SSEEvent {
  type: 'chunk' | 'file_start' | 'committed' | 'restart' | 'done' | 'error';
  [key: string]: any;
}

/** POST a JSON body and consume a `text/event-stream` response as it arrives.
 * EventSource can't be used here — it's GET-only and can't send an Authorization
 * header — so this reads the fetch body stream directly and splits it on the
 * SSE '\n\n' event boundary. A non-2xx response (e.g. 402 insufficient credits,
 * returned before the stream ever opens) is surfaced as an ApiError exactly
 * like apiFetch, not as a stream event. `onOpen` runs once the server has
 * answered 200 — it has the request then, even if the connection breaks
 * before the first event (a network error, not an ApiError). `signal` leaves
 * the stream: the server sees the client go, and the read rejects (AbortError).
 * Without a `body` it is a GET: a stream that is only read (a chat run in
 * flight, come back to — lib/chat.ts followRun). */
export async function* streamSSE(path: string, body: any, onOpen?: () => void, signal?: AbortSignal): AsyncGenerator<SSEEvent> {
  const token = loginToken();
  const res = await fetch(`${API_BASE}${path}`, body === undefined
    ? { method: 'GET', headers: authHeaders(token), signal }
    : { method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeaders(token) },
      body: JSON.stringify(body), signal });

  if (!res.ok) {
    await handleResponse(res, path, token); // always throws for a non-ok response
    return;
  }
  onOpen?.();
  if (!res.body) return;

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let sep: number;
    while ((sep = buf.indexOf('\n\n')) !== -1) {
      const block = buf.slice(0, sep);
      buf = buf.slice(sep + 2);
      for (const line of block.split('\n')) {
        if (line.startsWith('data: ')) {
          yield JSON.parse(line.slice(6)) as SSEEvent;
        }
      }
    }
  }
}
