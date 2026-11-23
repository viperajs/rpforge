import { useEffect, useMemo, useState } from 'react';
import { fontFaceCss, fontFiles, toDataUrl, type FontFaceData } from './nuiFonts';
import type { NuiFile } from './nuiPreview';

/** How long Design mode waits for the page's fonts before it shows the page
 * in its fallback fonts (they still swap in when they arrive). */
export const FONT_WAIT_MS = 2500;

// Each file once per visit: Design mode reopens, a version reloads the frame.
const cache = new Map<string, Promise<string>>();

function load(url: string): Promise<string> {
  let found = cache.get(url);
  if (!found) {
    found = fetch(url).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.arrayBuffer();
    }).then(toDataUrl);
    found.catch(() => cache.delete(url));
    cache.set(url, found);
  }
  return found;
}

/** The @font-face rules for the fonts the page asks for (lib/nuiFonts.ts),
 * fetched from this site — never from Google — and whether they are in. */
export function useNuiFonts(files: NuiFile[]): { ready: boolean; css: string } {
  const wanted = useMemo(() => fontFiles(files), [files]);
  const key = wanted.map((f) => f.url).join('|');
  const [done, setDone] = useState<{ key: string; css: string } | null>(null);
  useEffect(() => {
    if (!wanted.length) {
      setDone({ key, css: '' });
      return undefined;
    }
    let live = true;
    const timer = window.setTimeout(() => {
      if (live) setDone((d) => (d && d.key === key ? d : { key, css: '' }));
    }, FONT_WAIT_MS);
    void Promise.all(wanted.map((f) => load(f.url).then((src): FontFaceData => ({ ...f, src })).catch(() => null)))
      .then((faces) => {
        if (live) setDone({ key, css: fontFaceCss(faces.filter((f): f is FontFaceData => f !== null)) });
      });
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return done && done.key === key ? { ready: true, css: done.css } : { ready: false, css: '' };
}
