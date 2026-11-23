/** Design mode (2026-11-23): a NUI page's own fonts, without asking Google.
 *
 * ai/prompts/nui_design.md has every build load its fonts from Google Fonts
 * (the only CDN it may use), and the preview frame has no network
 * (`font-src data:`), so every generated UI showed in its fallback font. The
 * eight families the module's six directions name are hosted here, under
 * public/fonts/nui (woff2 from Fontsource, SIL Open Font License 1.1, each
 * family's OFL.txt beside its files): latin, latin-ext and cyrillic where the
 * family has them; one variable file a subset where the family is variable,
 * else 400–700.
 *
 * The page asks for a family by a Google Fonts <link> or @import, or by an
 * @font-face of its own whose files the preview can't load (hud2 ships its
 * Montserrat as woff2 files). Only those families, at the weights they name,
 * are fetched (by the component, from this site) and written into the page as
 * data: URLs after its own styles. A family not hosted keeps the page's own
 * fallback stack ('Bahnschrift', 'Segoe UI', sans-serif). Pure. */

import { pageName, type NuiFile } from './nuiPreview.ts';

export type FontSubset = 'latin' | 'latin-ext' | 'cyrillic';

export interface HostedFamily {
  family: string;
  slug: string;
  /** The weight axis of a variable family; null for a static one. */
  variable: [number, number] | null;
  /** A static family's weights. */
  weights: number[];
  subsets: FontSubset[];
}

export const NUI_FONT_BASE = '/fonts/nui';

export const NUI_FONTS: HostedFamily[] = [
  { family: 'Montserrat', slug: 'montserrat', variable: [100, 900], weights: [], subsets: ['latin', 'latin-ext', 'cyrillic'] },
  { family: 'Manrope', slug: 'manrope', variable: [200, 800], weights: [], subsets: ['latin', 'latin-ext', 'cyrillic'] },
  { family: 'Chakra Petch', slug: 'chakra-petch', variable: null, weights: [400, 500, 600, 700], subsets: ['latin', 'latin-ext'] },
  { family: 'IBM Plex Mono', slug: 'ibm-plex-mono', variable: null, weights: [400, 500, 600, 700], subsets: ['latin', 'latin-ext', 'cyrillic'] },
  { family: 'Cinzel', slug: 'cinzel', variable: [400, 900], weights: [], subsets: ['latin', 'latin-ext'] },
  { family: 'Orbitron', slug: 'orbitron', variable: [400, 900], weights: [], subsets: ['latin'] },
  { family: 'Rajdhani', slug: 'rajdhani', variable: null, weights: [400, 500, 600, 700], subsets: ['latin', 'latin-ext'] },
  { family: 'Barlow Condensed', slug: 'barlow-condensed', variable: null, weights: [400, 500, 600, 700], subsets: ['latin', 'latin-ext'] },
];

/** Google's (and Fontsource's) unicode-range of each subset. */
export const SUBSET_RANGES: Record<FontSubset, string> = {
  latin: 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,'
    + 'U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD',
  'latin-ext': 'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,'
    + 'U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF',
  cyrillic: 'U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116',
};

export interface FontFile {
  family: string;
  /** This site's file: /fonts/nui/<slug>/<slug>-<subset>-<wght|weight>-normal.woff2 */
  url: string;
  /** The @font-face font-weight: '100 900' for a variable file, '600' for a static one. */
  weight: string;
  unicodeRange: string;
}

/** A file with its bytes as a data: URL, ready for the page. */
export interface FontFaceData extends FontFile { src: string }

const hosted = (family: string) => NUI_FONTS.find((f) => f.family.toLowerCase() === family.trim().toLowerCase());

const GOOGLE_RE = /(?:https?:)?\/\/fonts\.googleapis\.com\/css2?\?[^"'()\s<>]+/gi;
const FONT_FACE_RE = /@font-face\s*\{([^{}]{0,2000})\}/gi;
const MAX_TEXT = 2_000_000;

const decode = (s: string) => s.replace(/&amp;/gi, '&').replace(/&#38;/g, '&');

/** The weights a Google Fonts family spec asks for: `Name:wght@500;800`,
 * `Name:ital,wght@0,400;1,700` (upright ones), `Name:wght@200..800`, the
 * old `Name:400,700i`; none named is Google's 400. */
function googleWeights(spec: string, css2: boolean): number[] {
  const [, axes = ''] = spec.split(':');
  if (!axes) return [400];
  const out: number[] = [];
  if (css2) {
    const [names, values = ''] = axes.split('@');
    const keys = names.split(',');
    const w = keys.indexOf('wght');
    const ital = keys.indexOf('ital');
    for (const tuple of values.split(';')) {
      const parts = tuple.split(',');
      if (ital !== -1 && parts[ital] === '1') continue;
      const value = w !== -1 ? parts[w] : undefined;
      if (!value) continue;
      const range = /^(\d{3})\.\.(\d{3})$/.exec(value);
      if (range) out.push(Number(range[1]), Number(range[2]));
      else if (/^\d{3}$/.test(value)) out.push(Number(value));
    }
  } else {
    for (const v of axes.split(',')) {
      const m = /^(\d{3})(?:i|italic)?$|^(regular|bold)$/i.exec(v.trim());
      if (m) out.push(m[1] ? Number(m[1]) : m[2].toLowerCase() === 'bold' ? 700 : 400);
    }
  }
  return out.length ? out : [400];
}

/** The families the page asks for, with the weights it names: from Google
 * Fonts links and @imports, and from @font-face rules of its own. */
export function requestedFonts(files: NuiFile[]): Map<string, Set<number>> {
  const out = new Map<string, Set<number>>();
  const add = (family: string, weights: number[]) => {
    const key = family.trim().replace(/\s+/g, ' ');
    if (!key || key.length > 60) return;
    const set = out.get(key) ?? new Set<number>();
    weights.forEach((w) => { if (w >= 100 && w <= 1000) set.add(w); });
    out.set(key, set);
  };
  const page = pageName(files);
  const sources = files.filter((f) => /\.(html?|css)$/i.test(f.name) || f.name === page);
  for (const f of sources) {
    const text = (f.content || '').slice(0, MAX_TEXT);
    for (const m of text.matchAll(GOOGLE_RE)) {
      const url = decode(m[0]);
      const css2 = /\/css2\?/i.test(url);
      const query = url.slice(url.indexOf('?') + 1);
      for (const pair of query.split('&')) {
        const [k, v = ''] = pair.split('=');
        if (k !== 'family') continue;
        let value = v;
        try { value = decodeURIComponent(v.replace(/\+/g, ' ')); } catch { value = v.replace(/\+/g, ' '); }
        for (const spec of css2 ? [value] : value.split('|')) {
          add(spec.split(':')[0], googleWeights(spec, css2));
        }
      }
    }
    for (const m of text.matchAll(FONT_FACE_RE)) {
      const body = m[1];
      const family = /font-family\s*:\s*(['"]?)([^;'"}]{1,60})\1/i.exec(body);
      if (!family) continue;
      const weight = /font-weight\s*:\s*(\d{3})(?:\s+(\d{3}))?/i.exec(body);
      const named = /font-weight\s*:\s*(bold|normal)/i.exec(body);
      add(family[2], weight ? [Number(weight[1]), ...(weight[2] ? [Number(weight[2])] : [])]
        : [named && named[1].toLowerCase() === 'bold' ? 700 : 400]);
    }
  }
  return out;
}

const nearest = (weights: number[], want: number) =>
  weights.reduce((best, w) => (Math.abs(w - want) < Math.abs(best - want) || (Math.abs(w - want) === Math.abs(best - want) && w > best) ? w : best), weights[0]);

/** The hosted files the page needs: every subset of each family it asks for
 * that is hosted — the variable file, or the nearest hosted weights. */
export function fontFiles(files: NuiFile[]): FontFile[] {
  const out: FontFile[] = [];
  for (const [name, wanted] of requestedFonts(files)) {
    const fam = hosted(name);
    if (!fam) continue;
    const dir = `${NUI_FONT_BASE}/${fam.slug}/${fam.slug}`;
    if (fam.variable) {
      for (const subset of fam.subsets) {
        out.push({ family: fam.family, url: `${dir}-${subset}-wght-normal.woff2`, weight: `${fam.variable[0]} ${fam.variable[1]}`,
          unicodeRange: SUBSET_RANGES[subset] });
      }
      continue;
    }
    const weights = [...new Set([...(wanted.size ? wanted : [400])].map((w) => nearest(fam.weights, w)))].sort();
    for (const w of weights) {
      for (const subset of fam.subsets) {
        out.push({ family: fam.family, url: `${dir}-${subset}-${w}-normal.woff2`, weight: String(w), unicodeRange: SUBSET_RANGES[subset] });
      }
    }
  }
  return out;
}

/** The @font-face rules for the page, from files whose bytes were fetched. */
export function fontFaceCss(faces: FontFaceData[]): string {
  return faces.filter((f) => /^data:font\/woff2;base64,[A-Za-z0-9+/=]+$/.test(f.src) && hosted(f.family))
    .map((f) => `@font-face{font-family:'${hosted(f.family)!.family}';font-style:normal;font-display:swap;`
      + `font-weight:${/^\d{3}(?: \d{3})?$/.test(f.weight) ? f.weight : '400'};src:url(${f.src}) format('woff2');`
      + `unicode-range:${/^[U+0-9A-F,-]+$/i.test(f.unicodeRange) ? f.unicodeRange : SUBSET_RANGES.latin};}`)
    .join('\n');
}

/** woff2 bytes as the data: URL the page's CSS loads them from. */
export function toDataUrl(bytes: ArrayBuffer | Uint8Array): string {
  const view = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  let binary = '';
  for (let i = 0; i < view.length; i += 0x8000) {
    binary += String.fromCharCode(...view.subarray(i, i + 0x8000));
  }
  return `data:font/woff2;base64,${btoa(binary)}`;
}
