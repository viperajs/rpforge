import { API_BASE, apiFetch, apiFetchForm } from './api';
import type { CheckResult, CtaTarget, PastedFile } from './scriptChecker';

/** POST /checker/check — the pasted files. Works signed out. */
export function checkFiles(files: PastedFile[]): Promise<CheckResult> {
  return apiFetch<CheckResult>('/checker/check', { method: 'POST', body: JSON.stringify({ files }) });
}

/** POST /checker/check/zip — the resource zip, read in memory on the server. */
export function checkZip(file: File): Promise<CheckResult> {
  const form = new FormData();
  form.append('file', file, file.name);
  return apiFetchForm<CheckResult>('/checker/check/zip', form);
}

/** A click on a link under a result: a counter for the admin panel, nothing
 * else travels. Fire and forget — keepalive so a navigation does not cancel it. */
export function recordCta(target: CtaTarget): void {
  void fetch(`${API_BASE}/checker/cta`, {
    method: 'POST',
    keepalive: true,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target }),
  }).catch(() => { /* a lost counter is fine */ });
}
