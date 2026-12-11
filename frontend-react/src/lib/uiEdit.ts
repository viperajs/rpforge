import { apiFetch, ApiError, streamSSE, type SSEEvent } from './api.ts';
import type { ChatFile } from './chat';
import type { FixChange } from './fix';
import type { EditBody, PageLook } from './designMode';
import type { VerificationReport } from './verification';

/** Design mode (2026-10-26): the API behind the preview's events, versions,
 * element edits, new designs, Undo and the version list (backend
 * /generations/{id}/ui*). */

/** One SendNUIMessage the client Lua sends (backend nui_preview.ui_messages). */
export interface UiEvent {
  key: string | null;
  value: string | null;
  payload: Record<string, unknown>;
  /** It shows the UI — what a backend from before 2026-11-23 marked, and
   * what Design mode then sent on load (lib/designMode.ts onLoadMessages). */
  opens: boolean;
  /** 'state': the page's own look (a HUD's stats, its config); 'screen': part
   * of a screen the Lua opens (a menu, a shop, a notification); 'close':
   * never sent by itself. Absent from a backend from before. */
  role?: 'state' | 'screen' | 'close';
  /** The screen it belongs to (its label), for a screen message. */
  screen?: string | null;
  file: string;
  line: number;
  /** Fields the Lua fills at run time: given a sample value here. */
  sample: string[];
}

/** A screen the Lua can open: its label and its messages (indexes into events), in order. */
export interface UiScreen { label: string; events: number[] }

/** What a NUI callback answers the page, from the Lua (and the server it asks). */
export interface UiCallback { name: string; response: unknown; sample: string[]; file: string; line: number }

export interface UiVersion {
  version: number;
  base_version: number | null;
  kind: 'original' | 'ui_edit' | 'ui_redesign';
  instruction: string | null;
  selector: string | null;
  credits_charged: number;
  free: boolean;
  created_at: string | null;
}

/** The version bar: what is on screen, the history and what the next edit costs. */
export interface UiVersionInfo {
  generation_id: number;
  version: number;
  versions: UiVersion[];
  can_undo: boolean;
  /** The diffs of the version on screen (none for version 1). */
  changes: FixChange[];
  free_edits_left: number;
  /** What the next element edit costs: 0 while a free edit is left. */
  edit_credits: number;
  redesign_credits: number;
}

export interface UiInfo extends UiVersionInfo {
  events: UiEvent[];
  /** Absent from a backend from before 2026-11-23. */
  screens?: UiScreen[];
  callbacks?: UiCallback[];
  page: string | null;
  /** What GetParentResourceName() returns (the resource's folder). */
  resource_name: string;
  busy: boolean;
  /** How New design works here: every file written out again ('redesign'),
   * edits that change the look of a bigger UI ('restyle'), or null — too large. */
  redesign?: 'redesign' | 'restyle' | null;
  /** The look of a page on the UI kit ("Try another look"); null for any other page. */
  look?: PageLook | null;
  /** Only when asked for (getUiInfo's withFiles): the version on screen's files. */
  files?: ChatFile[];
  verification?: VerificationReport | null;
}

/** A finished element edit or new design. */
export interface UiJobResult {
  version: number;
  files: ChatFile[];
  changes: FixChange[];
  summary: string[];
  verification: VerificationReport | null;
  ui: UiVersionInfo;
  credits_charged: number;
}

export interface UndoResult {
  version: number;
  files: ChatFile[];
  verification: VerificationReport | null;
  ui: UiVersionInfo;
}

export const getUiInfo = (generationId: number, withFiles = false) =>
  apiFetch<UiInfo>(`/generations/${generationId}/ui${withFiles ? '?files=true' : ''}`);

export const undoUi = (generationId: number, version: number) =>
  apiFetch<UndoResult>(`/generations/${generationId}/ui/undo`, { method: 'POST', body: JSON.stringify({ version }) });

/** Show version `to` instead of `version` (the one on screen). Free. */
export const restoreUi = (generationId: number, version: number, to: number) =>
  apiFetch<UndoResult>(`/generations/${generationId}/ui/restore`, { method: 'POST', body: JSON.stringify({ version, to }) });

/** `lost`: the connection broke after the server had the job — it may still
 * finish there (and be charged only if it is delivered). `cancelled`: the page
 * left it on purpose (Design mode closed while its code was being written). */
export type UiJobOutcome =
  | { ok: true; result: UiJobResult }
  | { ok: false; message: string; code?: string; status?: number; sent: boolean; lost?: boolean; cancelled?: boolean };

/** Reads a UI job's stream to its end. `onCommitted` runs when the model's
 * first answer is in (from then on, leaving no longer cancels it). */
export async function readUiJob(events: AsyncGenerator<SSEEvent>, onCommitted?: () => void): Promise<UiJobOutcome> {
  let sent = false;
  try {
    for await (const evt of events) {
      sent = true;
      if (evt.type === 'committed') onCommitted?.();
      else if (evt.type === 'done') {
        const r = evt.result ?? {};
        return {
          ok: true,
          result: {
            version: evt.version, files: evt.files ?? [], changes: r.changes ?? [], summary: r.summary ?? [],
            verification: r.verification ?? null, ui: evt.ui, credits_charged: evt.credits_charged ?? 0,
          },
        };
      } else if (evt.type === 'error') {
        return { ok: false, message: typeof evt.message === 'string' ? evt.message : 'The edit failed. Nothing was charged.', sent: true };
      }
    }
    return { ok: false, message: 'The connection closed before the edit finished. If it was already being checked, '
      + 'it finishes on the server and shows up as a new version.', sent, lost: sent };
  } catch (e) {
    if ((e as Error)?.name === 'AbortError') return { ok: false, message: 'Cancelled. Nothing was charged.', sent, cancelled: true };
    if (e instanceof ApiError) {
      const detail = e.body?.detail ?? {};
      return { ok: false, message: e.message, code: typeof detail.error === 'string' ? detail.error : undefined,
        status: e.status, sent: false };
    }
    return { ok: false, message: 'Connection lost — nothing was charged unless the edit was already being checked.', sent,
      lost: sent };
  }
}

/** One element edit: every pin of Design mode in one request (designMode.editRequest). */
export function editElement(generationId: number, body: EditBody, signal?: AbortSignal) {
  return streamSSE(`/generations/${generationId}/ui/edit`, body, undefined, signal);
}

export function redesignUi(generationId: number,
  body: { note: string; base_version: number; expected_credits: number; another_look?: boolean },
  signal?: AbortSignal) {
  return streamSSE(`/generations/${generationId}/ui/redesign`, body, undefined, signal);
}
