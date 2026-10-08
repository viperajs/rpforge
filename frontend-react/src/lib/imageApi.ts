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

export function deleteScreenshot(id: number): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/uploads/images/${id}`, { method: 'DELETE' });
}

// Object URLs of the screenshots shown in this tab. The image needs the login
// header, so <img src> can't load it straight from the API.
const urls = new Map<number, Promise<string>>();

export function screenshotUrl(id: number): Promise<string> {
  let url = urls.get(id);
  if (!url) {
    url = (async () => {
      const token = localStorage.getItem('rpforge_token');
      const res = await fetch(`${API_BASE}/uploads/images/${id}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new ApiError('Screenshot not available', res.status, null);
      return URL.createObjectURL(await res.blob());
    })();
    url.catch(() => urls.delete(id));
    urls.set(id, url);
  }
  return url;
}

/** A screenshot just picked: show it from the file itself, no download. */
export function rememberLocalScreenshot(id: number, file: Blob): void {
  urls.set(id, Promise.resolve(URL.createObjectURL(file)));
}
