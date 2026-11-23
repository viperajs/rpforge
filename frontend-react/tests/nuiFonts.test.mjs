import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, statSync } from 'node:fs';
import {
  NUI_FONTS, NUI_FONT_BASE, SUBSET_RANGES, fontFaceCss, fontFiles, requestedFonts, toDataUrl,
} from '../src/lib/nuiFonts.ts';
import { assemblePreview } from '../src/lib/nuiPreview.ts';

// Design mode's fonts (src/lib/nuiFonts.ts, 2026-11-23): the eight Google
// families ai/prompts/nui_design.md's directions name are hosted under
// public/fonts/nui and written into the preview as data: URLs — only for a
// family the page asks for and this site hosts. The frame never asks Google.

const page = (head, extra = []) => [
  { name: 'fxmanifest.lua', content: "ui_page 'html/index.html'" },
  { name: 'html/index.html', content: `<html><head>${head}<link rel="stylesheet" href="style.css"></head><body></body></html>` },
  { name: 'html/style.css', content: '' },
  ...extra,
];
const link = (q) => `<link href="https://fonts.googleapis.com/css2?${q}&amp;display=swap" rel="stylesheet">`;

test('every family the design module names is hosted, with its licence and every file', () => {
  const module = readFileSync(new URL('../../ai/prompts/nui_design.md', import.meta.url), 'utf8');
  const directions = module.slice(module.indexOf('### Directions'), module.indexOf('### FiveM is not'));
  for (const family of ['Montserrat', 'Manrope', 'Chakra Petch', 'IBM Plex Mono', 'Cinzel', 'Orbitron', 'Rajdhani',
    'Barlow Condensed']) {
    assert.ok(directions.includes(family), `${family} is in the module's directions`);
    assert.ok(NUI_FONTS.some((f) => f.family === family), `${family} is hosted`);
  }
  for (const fam of NUI_FONTS) {
    const dir = new URL(`../public${NUI_FONT_BASE}/${fam.slug}/`, import.meta.url);
    assert.match(readFileSync(new URL('OFL.txt', dir), 'utf8'), /SIL Open Font License/);
    for (const subset of fam.subsets) {
      for (const w of fam.variable ? ['wght'] : fam.weights) {
        const file = new URL(`${fam.slug}-${subset}-${w}-normal.woff2`, dir);
        assert.ok(existsSync(file), file.pathname);
        assert.equal(readFileSync(file).subarray(0, 4).toString('latin1'), 'wOF2');
        assert.ok(statSync(file).size < 200_000);
      }
    }
  }
});

test('a Google Fonts link: only the families it names, at the weights it names', () => {
  const files = page(link('family=Rajdhani:wght@500;700&family=Orbitron:wght@700&family=Inter:wght@400'));
  assert.deepEqual([...requestedFonts(files)].map(([f, w]) => [f, [...w]]),
    [['Rajdhani', [500, 700]], ['Orbitron', [700]], ['Inter', [400]]]);
  const out = fontFiles(files);
  assert.deepEqual([...new Set(out.map((f) => f.family))], ['Rajdhani', 'Orbitron']);   // Inter isn't hosted: its fallback stays
  assert.deepEqual(out.filter((f) => f.family === 'Rajdhani').map((f) => [f.url.split('/').pop(), f.weight]), [
    ['rajdhani-latin-500-normal.woff2', '500'], ['rajdhani-latin-ext-500-normal.woff2', '500'],
    ['rajdhani-latin-700-normal.woff2', '700'], ['rajdhani-latin-ext-700-normal.woff2', '700']]);
  // A variable family: one file a subset, its whole weight axis.
  assert.deepEqual(out.filter((f) => f.family === 'Orbitron').map((f) => [f.url, f.weight]),
    [['/fonts/nui/orbitron/orbitron-latin-wght-normal.woff2', '400 900']]);
});

test('weights as Google writes them: ranges, italics, the old API, none', () => {
  const weights = (q) => [...[...requestedFonts(page(link(q))).values()][0]];
  assert.deepEqual(weights('family=Chakra+Petch:ital,wght@0,600;1,700'), [600]);
  assert.deepEqual(weights('family=Manrope:wght@200..800'), [200, 800]);
  assert.deepEqual(weights('family=Cinzel'), [400]);
  const old = requestedFonts(page('<link href="https://fonts.googleapis.com/css?family=Montserrat:400,800i|IBM+Plex+Mono:600" rel="stylesheet">'));
  assert.deepEqual([...old].map(([f, w]) => [f, [...w]]), [['Montserrat', [400, 800]], ['IBM Plex Mono', [600]]]);
  // A static family's weight not hosted: the nearest one.
  const heavy = fontFiles(page(link('family=Barlow+Condensed:wght@800;300')));
  assert.deepEqual([...new Set(heavy.map((f) => f.weight))], ['400', '700']);
});

test('an @import in the page\'s CSS, and an @font-face of its own the frame can\'t load', () => {
  const imported = page('', [{ name: 'html/style.css', content: "@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@600&display=swap');" }]);
  assert.deepEqual(fontFiles(imported).map((f) => f.family), ['Manrope', 'Manrope', 'Manrope']);
  // hud2 ships Montserrat as woff2 files: a generation carries no font file, and the frame loads only data: URLs.
  const own = page('', [{ name: 'html/style.css', content:
    "@font-face { font-family: 'Montserrat'; font-weight: 800; src: url(fonts/montserrat-latin-800-normal.woff2) format('woff2'); }" }]);
  assert.deepEqual(fontFiles(own).map((f) => f.url.split('/').pop()),
    ['montserrat-latin-wght-normal.woff2', 'montserrat-latin-ext-wght-normal.woff2', 'montserrat-cyrillic-wght-normal.woff2']);
  // A family used without being loaded is the game's fallback too: nothing.
  assert.deepEqual(fontFiles(page('<style>body { font-family: Montserrat, sans-serif; }</style>')), []);
  assert.deepEqual(fontFiles(page('')), []);
});

test('the rules are written after the page\'s own styles, as data: URLs only', () => {
  const files = page(link('family=Orbitron:wght@700'));
  const src = toDataUrl(new Uint8Array([0x77, 0x4f, 0x46, 0x32, 1, 2, 3]));
  assert.equal(src, 'data:font/woff2;base64,d09GMgECAw==');
  const css = fontFaceCss([...fontFiles(files).map((f) => ({ ...f, src })),
    { family: 'Orbitron', url: 'x', weight: '700', unicodeRange: SUBSET_RANGES.latin, src: 'https://fonts.gstatic.com/x.woff2' },
    { family: 'Comic Sans', url: 'x', weight: '400', unicodeRange: SUBSET_RANGES.latin, src }]);
  assert.equal((css.match(/@font-face/g) || []).length, 1);                     // not a URL, not a family we host
  assert.ok(css.includes("font-family:'Orbitron'") && css.includes('font-weight:400 900') && css.includes(src));
  const html = assemblePreview(files, 'r', { fontCss: css }).html;
  assert.ok(html.indexOf('data-rpforge-fonts') < html.indexOf('</head>'));
  assert.ok(!html.includes('fonts.googleapis.com'));                            // the link itself is never loaded
  assert.ok(html.indexOf('data-rpforge-file="html/style.css"') < html.indexOf('data-rpforge-fonts'));
});
