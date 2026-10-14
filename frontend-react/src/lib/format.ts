export function formatFullDate(iso: string | null | undefined): string {
  if (!iso) return '';
  const s = iso.endsWith('Z') || /[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`;
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const s = iso.endsWith('Z') || /[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`;
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function fwClass(fw?: string | null): string {
  if (!fw) return 'fw-standalone';
  const f = fw.toLowerCase();
  if (f === 'esx') return 'fw-esx';
  if (f === 'qbcore') return 'fw-qbcore';
  if (f === 'qbox') return 'fw-qbox';
  return 'fw-standalone';
}

/** Save a Blob as a download. */
export function saveBlob(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  // Revoking in the same tick can cancel the download in Firefox and Safari.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function safeFilename(title: string): string {
  return title.replace(/[^a-z0-9_\-]/gi, '_').toLowerCase().slice(0, 40) || 'rpforge';
}

export async function copyToClipboard(text: string): Promise<void> {
  if (
    navigator.clipboard &&
    (location.protocol === 'https:' ||
      location.hostname === 'localhost' ||
      location.hostname === '127.0.0.1')
  ) {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch {
      /* fall through */
    }
  }
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.style.cssText =
    'position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;pointer-events:none';
  document.body.appendChild(ta);
  ta.focus();
  ta.select();
  try {
    if (!document.execCommand('copy')) throw new Error('copy was blocked');
  } finally {
    document.body.removeChild(ta);
  }
}

export function downloadFile(content: string, filename: string, type: string): void {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([content], { type }));
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export function formatContent(text?: string): string {
  if (!text) return '';
  let t = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
  t = t.replace(/\*\*(.*?)\*\*/g, '<strong class="text-amber-300">$1</strong>');
  t = t.replace(/^\d+\.\s(.+)$/gm, '<li>$1</li>');
  t = t.replace(/^[-•]\s(.+)$/gm, '<li>$1</li>');
  t = t.replace(/((<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>');
  const parts = t.split(/\n\n+/);
  return parts
    .map((p) =>
      p.trim()
        ? p.includes('<ul>')
          ? p
          : `<p>${p.replace(/\n/g, '<br>')}</p>`
        : ''
    )
    .join('');
}
