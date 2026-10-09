import { API_BASE, ApiError, apiFetch, apiFetchForm } from './api';

/** Screenshot → script: the screenshots API (backend main /uploads/images).
 * A screenshot is uploaded as soon as it is picked and sent with a message by
 * id; the server keeps it for at most 24 hours. */

export interface Screenshot {
  id: number;
  media_type: string;
  width: number;
  height: number;
  /** False once the server deleted it (24 h). */
  available: boolean;
  expires_at: string | null;
}

export function uploadScreenshot(file: File): Promise<Screenshot> {
  const form = new FormData();
  form.append('file', file, file.name);
  return apiFetchForm<Screenshot>('/uploads/images', form);
}

/** `keepalive`: still sent when the page is being closed or reloaded. */
export function deleteScreenshot(id: number, { keepalive = false } = {}): Promise<{ deleted: boolean }> {
  forget(id);
  return apiFetch<{ deleted: boolean }>(`/uploads/images/${id}`, { method: 'DELETE', keepalive });
}

// Object URLs of the screenshots shown in this tab. The image needs the login
// header, so <img src> can't load it straight from the API. Each is revoked
// when its screenshot is deleted, or a while after nothing shows it any more
// (switching threads shows the same screenshots again a moment later).
interface Cached { url: Promise<string>; users: number; timer: number | null }
const urls = new Map<number, Cached>();
const RELEASE_AFTER_MS = 60_000;

function forget(id: number): void {
  const entry = urls.get(id);
  if (!entry) return;
  urls.delete(id);
  if (entry.timer !== null) window.clearTimeout(entry.timer);
  entry.url.then((u) => URL.revokeObjectURL(u), () => { /* never loaded */ });
}

/** The screenshot's object URL; call release() once it is no longer shown. */
export function screenshotUrl(id: number): { url: Promise<string>; release: () => void } {
  let entry = urls.get(id);
  if (!entry) {
    const url = (async () => {
      const token = localStorage.getItem('rpforge_token');
      const res = await fetch(`${API_BASE}/uploads/images/${id}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new ApiError('Screenshot not available', res.status, null);
      return URL.createObjectURL(await res.blob());
    })();
    const created: Cached = { url, users: 0, timer: null };
    url.catch(() => { if (urls.get(id) === created) urls.delete(id); });
    urls.set(id, created);
    entry = created;
  }
  const held = entry;
  held.users += 1;
  if (held.timer !== null) { window.clearTimeout(held.timer); held.timer = null; }
  let released = false;
  return {
    url: held.url,
    release: () => {
      if (released) return;
      released = true;
      held.users -= 1;
      if (held.users === 0 && urls.get(id) === held) held.timer = window.setTimeout(() => forget(id), RELEASE_AFTER_MS);
    },
  };
}

/** A screenshot just uploaded: shown from the picture itself, no download. */
export function rememberLocalScreenshot(id: number, file: Blob): void {
  forget(id);
  urls.set(id, { url: Promise.resolve(URL.createObjectURL(file)), users: 0, timer: null });
}
