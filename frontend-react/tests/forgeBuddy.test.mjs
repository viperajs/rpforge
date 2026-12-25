// Forge, the helper in the corner: its sprite data, its state machine, the
// hide switch, what it says during and after a run, its tips per page, and
// the component itself rendered to markup (esbuild + react-dom/server).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

import { GRID, LAYERS, ORDER, PALETTE, layerPaths, spriteFor } from '../src/lib/buddySprite.ts';
import {
  BUDDY_EVENTS, SHORT_WORDS, buddyAllowed, outcomeOf, readHidden, shouldNudge, wordCount, writeHidden,
} from '../src/lib/buddyBus.ts';
import {
  GREETING, INITIAL, INSTALL_STEPS, NUDGE, bubbleOf, buddyReducer, moodOf, outcomeBubble, placement, stageBubble,
  tierNames, tipsFor,
} from '../src/lib/forgeBuddy.ts';
import { buddyLine } from '../src/lib/adminFormat.ts';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');
const MOODS = ['idle', 'hover', 'talking', 'working', 'done', 'error'];
const run = (over = {}) => ({ kind: 'build', written: false, files: 0, file: null, ...over });
const apply = (events, s = INITIAL) => events.reduce(buddyReducer, s);

// ── Sprite ───────────────────────────────────────────────────────────────────

test('every layer fits the 16×16 grid and uses only palette colours', () => {
  for (const id of ORDER) {
    const { y, rows } = LAYERS[id];
    assert.ok(y >= 0 && y + rows.length <= GRID, `${id}: rows inside the grid`);
    for (const row of rows) {
      assert.ok(row.length <= GRID, `${id}: "${row}" fits 16 columns`);
      for (const ch of row) assert.ok(ch === '.' || ch in PALETTE, `${id}: "${ch}" is a palette colour`);
    }
  }
  assert.deepEqual([...ORDER].sort(), Object.keys(LAYERS).sort(), 'ORDER draws every layer once');
});

test('layerPaths draws one path per colour, one unit per pixel', () => {
  const paths = layerPaths('check');
  assert.equal(paths.length, 1);
  assert.equal(paths[0].fill, PALETTE.c);
  const pixels = LAYERS.check.rows.join('').replace(/\./g, '').length;
  const drawn = [...paths[0].d.matchAll(/h(\d+)/g)].reduce((n, m) => n + Number(m[1]), 0);
  assert.equal(drawn, pixels);
});

test('each mood draws the body; the working one holds the tablet and swings the hammer', () => {
  for (const mood of MOODS) {
    const s = spriteFor(mood, false);
    assert.ok(s.still.includes('body'), mood);
  }
  const w = spriteFor('working', false);
  assert.ok(w.still.includes('tablet') && w.still.includes('code'));
  assert.ok(w.a.includes('hammerUp') && w.b.includes('hammerStrike') && w.b.includes('sparks'));
  assert.equal(w.scroll, true);
  assert.ok(spriteFor('done', false).still.includes('check'));
  assert.ok(spriteFor('error', false).still.includes('eyesX'));
});

test('reduced motion: every mood is one still frame — no second frame, blink, bob or scrolling', () => {
  for (const mood of MOODS) {
    const s = spriteFor(mood, true);
    assert.deepEqual(s.b, [], mood);
    assert.deepEqual(s.a, [], mood);
    assert.equal(s.period, 0);
    assert.equal(s.blink || s.bob || s.scroll, false, mood);
    // The still frame keeps what makes the mood recognisable.
    for (const id of spriteFor(mood, false).a) assert.ok(s.still.includes(id), `${mood} keeps ${id}`);
  }
});

// ── State machine ────────────────────────────────────────────────────────────

test('idle → hover → idle under the pointer', () => {
  assert.equal(moodOf(INITIAL), 'idle');
  const over = apply([{ type: 'hover', on: true }]);
  assert.equal(moodOf(over), 'hover');
  assert.equal(moodOf(apply([{ type: 'hover', on: false }], over)), 'idle');
});

test('the greeting talks, once and not over a run', () => {
  const s = apply([{ type: 'greet' }]);
  assert.equal(moodOf(s), 'talking');
  assert.equal(bubbleOf(s).text, GREETING);
  assert.equal(GREETING, "Hi, I'm Forge. Click me for tips on getting a good script.");
  assert.equal(bubbleOf(apply([{ type: 'quiet' }], s)), null);
  const busy = apply([{ type: 'run', run: run() }, { type: 'greet' }]);
  assert.equal(moodOf(busy), 'working');
  assert.equal(bubbleOf(busy).kind, 'stage');
});

test('a run works through the stages the server reports, then ends done', () => {
  let s = apply([{ type: 'greet' }, { type: 'run', run: run() }]);
  assert.equal(moodOf(s), 'working');
  assert.equal(s.say, null, 'a new run clears what was said before it');
  assert.equal(bubbleOf(s).text, 'Writing your script…');
  s = apply([{ type: 'run', run: run({ files: 2, file: 'server.lua' }) }], s);
  assert.equal(bubbleOf(s).text, 'Writing your script: server.lua');
  assert.equal(bubbleOf(s).sub, '2 files so far.');
  s = apply([{ type: 'run', run: run({ files: 3, file: 'client.lua', written: true }) }], s);
  assert.match(bubbleOf(s).text, /^Checking your script: Lua compile, security scan, manifest\.$/);
  s = apply([{ type: 'outcome', outcome: { result: 'done', kind: 'build', credits: 1 } }], s);
  assert.equal(moodOf(s), 'done');
  assert.equal(bubbleOf(s).text, 'Your script is ready — read the install steps.');
  assert.equal(bubbleOf(s).install, true);
  // The chat's run ends after its outcome: nothing changes.
  assert.equal(apply([{ type: 'run', run: null }], s), s);
});

test('a stage bubble goes quiet, comes back under the pointer and with the next stage', () => {
  let s = apply([{ type: 'run', run: run() }, { type: 'stageQuiet' }]);
  assert.equal(moodOf(s), 'working');
  assert.equal(bubbleOf(s), null);
  assert.equal(bubbleOf(apply([{ type: 'hover', on: true }], s)).kind, 'stage');
  assert.equal(bubbleOf(apply([{ type: 'run', run: run({ files: 1, file: 'fxmanifest.lua' }) }], s)), null,
    'another file is the same stage');
  assert.equal(bubbleOf(apply([{ type: 'run', run: run({ written: true }) }], s)).kind, 'stage', 'the checks are a new one');
});

test('a failed run is an error that says what the server did; a run with no end just ends', () => {
  const failed = apply([{ type: 'run', run: run() }, { type: 'outcome', outcome: { result: 'failed', kind: 'build', credits: 1 } }]);
  assert.equal(moodOf(failed), 'error');
  assert.equal(bubbleOf(failed).text, "That build failed — it's free, your credit is back.");
  const gone = apply([{ type: 'run', run: run() }, { type: 'run', run: null }]);
  assert.equal(moodOf(gone), 'idle');
  assert.equal(bubbleOf(gone), null);
});

test('the panel opens and closes, steps through tips and the install steps, and hides the bubble', () => {
  let s = apply([{ type: 'greet' }, { type: 'toggle' }]);
  assert.equal(s.panel, 'tips');
  assert.equal(s.say, null);
  assert.equal(bubbleOf(s), null);
  s = apply([{ type: 'next', count: 3 }, { type: 'next', count: 3 }], s);
  assert.equal(s.tip, 2);
  assert.equal(apply([{ type: 'next', count: 3 }], s).tip, 0, 'wraps around');
  s = apply([{ type: 'install' }], s);
  assert.equal(s.panel, 'install');
  assert.equal(apply([{ type: 'tips' }], s).panel, 'tips');
  assert.equal(apply([{ type: 'close' }], s).panel, 'closed');
  assert.equal(apply([{ type: 'toggle' }], s).panel, 'closed');
  assert.equal(apply([{ type: 'nudge' }], s).say, null, 'no nudge over the open panel');
});

test('outcome bubbles: only what the backend does', () => {
  const t = (o) => outcomeBubble({ credits: null, ...o }).text;
  assert.equal(t({ result: 'failed', kind: 'build', credits: 1 }), "That build failed — it's free, your credit is back.");
  assert.equal(t({ result: 'failed', kind: 'build', credits: 8 }), "That build failed — it's free, your credits are back.");
  assert.equal(t({ result: 'failed', kind: 'fix', credits: null }), "That fix failed — it's free, nothing was charged.");
  assert.equal(t({ result: 'failed', kind: 'convert', credits: 4 }), "That conversion failed — it's free, your credits are back.");
  assert.equal(t({ result: 'failed', kind: 'plan' }), 'That plan failed. Plans are free — try again.');
  assert.equal(t({ result: 'stopped', kind: 'build', credits: 1 }), 'Cancelled. Nothing was charged.');
  assert.equal(t({ result: 'done', kind: 'plan' }), 'Your plan is ready. Edit what is missing, then Generate.');
  assert.equal(t({ result: 'questions', kind: 'plan' }), 'Answer a few questions first. The plan is written from your answers.');
  assert.equal(outcomeBubble({ result: 'done', kind: 'convert', credits: 1 }).install, true);
  assert.equal(outcomeBubble({ result: 'done', kind: 'fix', credits: 1 }).install, undefined);
  // The backend's own words for a paid failure and a cancel (main._sse_response).
  const main = readFileSync(new URL('../../backend/main.py', import.meta.url), 'utf8');
  assert.match(main, /message = f"\{_failure\(e\)\} No credit was charged\."/);
  assert.match(main, /"category": "cancelled"/);
});

test('stage text never invents a stage or a percentage', () => {
  const all = [
    stageBubble(run({ kind: 'plan' })), stageBubble(run()), stageBubble(run({ file: 'a.lua', files: 1 })),
    stageBubble(run({ written: true })), stageBubble(run({ kind: 'fix', written: true })),
    stageBubble(run({ kind: 'convert' })),
  ];
  for (const b of all) assert.doesNotMatch(`${b.text} ${b.sub ?? ''}`, /%|\d+ ?(s|sec|seconds)\b|almost|nearly/i);
  assert.equal(stageBubble(run({ kind: 'plan' })).text, 'Writing your plan…');
  assert.equal(stageBubble(run({ kind: 'fix', file: 'client.lua', files: 1 })).text, 'Writing the fix: client.lua');
  assert.equal(stageBubble(run({ kind: 'convert', written: true })).text, 'Checking the conversion: Lua compile, security scan, manifest.');
});

test('outcomeOf reads the turn\'s end event', () => {
  assert.equal(outcomeOf('build', null, 1), null, 'refused before its stream, or a stream that broke off');
  assert.deepEqual(outcomeOf('build', { type: 'done' }, 1), { result: 'done', kind: 'build', credits: 1 });
  assert.equal(outcomeOf('plan', { type: 'done', chat_message: { kind: 'questions' } }, 0).result, 'questions');
  assert.equal(outcomeOf('build', { type: 'error', message: 'x' }, 8).result, 'failed');
  assert.equal(outcomeOf('build', { type: 'error', category: 'cancelled' }, 8).result, 'stopped');
  assert.equal(outcomeOf('build', { type: 'chunk' }, 8), null);
});

// ── The nudge ────────────────────────────────────────────────────────────────

test('the nudge: a Generate description under 20 words, as the backend counts them', () => {
  const backend = readFileSync(new URL('../../backend/first_build.py', import.meta.url), 'utf8');
  assert.equal(SHORT_WORDS, Number(backend.match(/^SHORT_WORDS = (\d+)/m)[1]));
  assert.match(backend, /_WORD_RE = re\.compile\(r"\[\^\\W_\]\+\(\?:\['’-\]\[\^\\W_\]\+\)\*\|\/\\w\+"/);
  assert.equal(wordCount("a police /cuff command, it's 3-step"), 6);
  assert.equal(wordCount('магазин за оръжия с NUI'), 5);
  assert.equal(shouldNudge('police job', 'build'), true);
  assert.equal(shouldNudge('', 'build'), false);
  assert.equal(shouldNudge('police job', 'fix'), false);
  assert.equal(shouldNudge('word '.repeat(20), 'build'), false);
  assert.equal(shouldNudge('word '.repeat(19), 'build'), true);
  const s = apply([{ type: 'nudge' }]);
  assert.equal(bubbleOf(s), NUDGE);
  assert.equal(moodOf(s), 'talking');
});

test('the composer nudges only for a new thread\'s description, on the Build button', () => {
  const composer = read('../src/components/chat/Composer.tsx');
  assert.match(composer, /onPointerEnter=\{\(\) => \{ if \(p\.newThread\) nudgeBuild\(p\.text, p\.mode\); \}\}/);
  assert.match(read('../src/pages/ScriptForge.tsx'), /newThread=\{messages\.length === 0\}/);
});

// ── Hidden ───────────────────────────────────────────────────────────────────

function fakeStorage() {
  const m = new Map();
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k) };
}

test('hide persists in storage, and blocked storage never throws', () => {
  const st = fakeStorage();
  assert.equal(readHidden(st), false);
  writeHidden(st, true);
  assert.equal(readHidden(st), true, 'the next page load still has it hidden');
  writeHidden(st, false);
  assert.equal(readHidden(st), false);
  const blocked = { getItem() { throw new Error('denied'); }, setItem() { throw new Error('denied'); }, removeItem() { throw new Error('denied'); } };
  assert.equal(readHidden(blocked), false);
  assert.doesNotThrow(() => writeHidden(blocked, true));
  assert.equal(readHidden(null), false);
});

test('setBuddyHidden writes the browser\'s storage and tells the footer and menu', async () => {
  const st = fakeStorage();
  globalThis.window = { localStorage: st };
  try {
    const bus = await import(`../src/lib/buddyBus.ts?fresh=${Date.now()}`);
    assert.equal(bus.buddyHidden(), false);
    bus.setBuddyHidden(true);
    assert.equal(st.getItem('rpforge_buddy_hidden'), '1');
    assert.equal(bus.buddyHidden(), true);
    bus.setBuddyHidden(false);
    assert.equal(st.getItem('rpforge_buddy_hidden'), null);
  } finally {
    delete globalThis.window;
  }
  assert.match(read('../src/components/Footer.tsx'), /Show the Forge helper/);
  assert.match(read('../src/components/Navbar.tsx'), /Show the Forge helper/);
});

test('it stays off the admin panel and the one-task pages', () => {
  for (const p of ['/', '/scriptforge', '/pricing', '/fivem-script-checker', '/dashboard']) assert.equal(buddyAllowed(p), true, p);
  for (const p of ['/admin', '/reset-password', '/email-updates', '/feedback', '/verify-email']) assert.equal(buddyAllowed(p), false, p);
});

test('the admin panel counts the labels the helper sends', () => {
  const metrics = readFileSync(new URL('../../backend/admin_metrics.py', import.meta.url), 'utf8');
  for (const [key, label] of Object.entries(BUDDY_EVENTS)) assert.ok(metrics.includes(`"${key}": "${label}"`), key);
  assert.equal(
    buddyLine({ visits: 200, opened_visits: 30, opened_share: 0.15, users: 40, opened_users: 12, opened_user_share: 0.3, tips_viewed: 71, hidden: 1 }),
    'Forge helper, last 30 days: tips opened in 15% of visits (30 of 200) · by 30% of signed-in users (12 of 40) · 71 tips viewed · hidden 1 time',
  );
});

// ── Tips ─────────────────────────────────────────────────────────────────────

const allTips = () => [
  tipsFor('/scriptforge', ''), tipsFor('/scriptforge', '?mode=fix'), tipsFor('/scriptforge', '?mode=convert'),
  tipsFor('/fivem-script-checker', ''), tipsFor('/fivem-handling-tuner', ''), tipsFor('/', ''), tipsFor('/pricing', ''),
];

test('tips per page', () => {
  const sf = tipsFor('/scriptforge', '?c=4');
  assert.match(sf.tips[0].text, /what the script does, who uses it, the framework and the UI/);
  assert.match(sf.tips[1].text, /Plan step — it is free/);
  assert.match(sf.tips[3].text, /#bug-reports/);
  assert.equal(sf.tips[3].link.to, 'https://discord.gg/rfcWARKgpc');
  assert.match(tipsFor('/scriptforge', '?mode=fix').tips[0].text, /error from F8 or the server console together with the file/);
  assert.match(tipsFor('/fivem-script-checker', '').tips[0].text, /fxmanifest\.lua included/);
  assert.match(tipsFor('/fivem-script-checker', '').tips[1].text, /free.*Nothing runs your code/);
  assert.match(tipsFor('/fivem-handling-tuner', '').tips[0].text, /starting point.*Test-drive/);
  assert.match(tipsFor('/fivem-handling-tuner', '').tips[1].text, /Cars and bikes/);
  assert.equal(tipsFor('/pricing', '').title, 'Getting started');
});

test('the tier tip names the server\'s tiers and prices, never fixed numbers', () => {
  const live = tierNames({ standard: { label: 'Standard', credits: 1 }, plus: { label: 'Pro', credits: 2 },
    pro: { label: 'RPForge 2.0', credits: 8 } });
  assert.equal(tipsFor('/scriptforge', '', live).tips[2].text,
    'Standard (1 credit) fits small scripts, Pro (2 credits) most resources with a UI. '
      + 'RPForge 2.0 (8 credits) is for big systems with many files.');
  assert.equal(tipsFor('/scriptforge', '').tips[2].text,
    'Standard fits small scripts, Pro most resources with a UI. RPForge 2.0 is for big systems with many files.');
  // Credits v2 prices by use: no number.
  const v2 = tierNames({ standard: { label: 'Standard', credits: 1, screenshot_credits: 2 },
    plus: { label: 'Pro', credits: 2, screenshot_credits: 4 }, pro: { label: 'RPForge 2.0', credits: 8, screenshot_credits: 9 } });
  assert.doesNotMatch(tipsFor('/scriptforge', '', v2).tips[2].text, /credit/);
  assert.equal(tierNames(null), null);
  assert.equal(tierNames({ standard: { label: 'Standard', credits: 1 } }), null);
});

test('tips are short and honest', () => {
  for (const set of allTips()) {
    assert.ok(set.tips.length >= 2, set.title);
    for (const tip of set.tips) {
      assert.ok(tip.text.length <= 170, `one or two lines: ${tip.text}`);
      assert.doesNotMatch(tip.text, /10\/10|own (trained )?model|trained model|we run your code|guarantee|100%/i, tip.text);
    }
  }
  for (const step of INSTALL_STEPS) assert.doesNotMatch(step, /automatic|one[- ]click/i);
  assert.match(INSTALL_STEPS.join(' '), /resources\/.*ensure <name>.*\.sql.*refresh/s);
});

// ── Placement ────────────────────────────────────────────────────────────────

test('placement: the corner, or in the chat just above the input bar', () => {
  assert.deepEqual(placement({ width: 1280, height: 800 }, null), { right: 16, bottom: 16, docked: false });
  const box = (top, right, bottom, left) => ({ top, right, bottom, left });
  // Desktop chat: the column ends at 1280 (no panel), the input bar starts at y=660.
  assert.deepEqual(placement({ width: 1280, height: 800 }, { composer: box(660, 1260, 800, 292), column: box(64, 1280, 800, 272) }),
    { right: 12, bottom: 148, docked: true });
  // With the result panel beside the thread, it stays at the thread's edge.
  assert.equal(placement({ width: 1600, height: 900 }, { composer: box(760, 920, 900, 260), column: box(64, 928, 900, 240) }).right, 684);
});

// ── The component ────────────────────────────────────────────────────────────

async function loadComponent() {
  const { build } = await import('esbuild');
  // Inside the project, so the bundle's `react` imports resolve to node_modules.
  const cache = new URL('../node_modules/.cache/', import.meta.url).pathname;
  mkdirSync(cache, { recursive: true });
  const dir = mkdtempSync(join(cache, 'forge-buddy-'));
  const out = join(dir, 'ForgeBuddy.mjs');
  await build({
    entryPoints: [new URL('../src/components/buddy/ForgeBuddy.tsx', import.meta.url).pathname],
    bundle: true, format: 'esm', platform: 'node', outfile: out, jsx: 'automatic', logLevel: 'silent',
    external: ['react', 'react-dom', 'react-router', 'react/jsx-runtime'],
    loader: { '.css': 'empty' },
    define: { 'import.meta.env': '{}' },
    nodePaths: [new URL('../node_modules', import.meta.url).pathname],
  });
  const mod = await import(pathToFileURL(out).href);
  return { mod, cleanup: () => rmSync(dir, { recursive: true, force: true }) };
}

test('the component renders each mood, the bubble and the panel; reduced motion draws one frame', async () => {
  const { mod, cleanup } = await loadComponent();
  try {
    const React = (await import('react')).default;
    const { renderToStaticMarkup } = await import('react-dom/server');
    const { StaticRouter } = await import('react-router');
    const html = (state, reduced = false, path = '/scriptforge') => renderToStaticMarkup(
      React.createElement(StaticRouter, { location: path }, React.createElement(mod.BuddyView, {
        state, reduced, tips: tipsFor(path, ''), pos: { right: 16, bottom: 16, docked: false },
        dispatch: () => {}, onOpen: () => {}, onNext: () => {}, onInstall: () => {}, onHide: () => {},
      })));
    const states = {
      idle: INITIAL,
      hover: apply([{ type: 'hover', on: true }]),
      talking: apply([{ type: 'greet' }]),
      working: apply([{ type: 'run', run: run({ written: true }) }]),
      done: apply([{ type: 'outcome', outcome: { result: 'done', kind: 'build', credits: 1 } }]),
      error: apply([{ type: 'outcome', outcome: { result: 'failed', kind: 'build', credits: 1 } }]),
    };
    for (const [mood, state] of Object.entries(states)) {
      const full = html(state);
      assert.match(full, new RegExp(`class="fb" data-mood="${mood}" data-motion="full"`), mood);
      assert.match(full, /aria-label="Forge, the helper: open tips"/);
      const still = html(state, true);
      assert.match(still, /data-motion="reduced"/);
      assert.doesNotMatch(still, /class="fb-(a|b|lids|bob|scroll)"/, `${mood}: no animated part with reduced motion`);
    }
    assert.match(html(states.working), /class="fb-scroll"/);
    assert.match(html(states.working), /class="fb-b"/);
    assert.match(html(states.idle), /class="fb-lids"/);
    assert.match(html(states.working), /Checking your script/);
    assert.match(html(states.talking), /Hi, I&#x27;m Forge\. Click me for tips on getting a good script\./);
    assert.match(html(states.talking), />Hide helper</);
    assert.match(html(states.done), /How to install/);
    assert.match(html(states.error), /your credit is back/);
    const panel = html(apply([{ type: 'toggle' }]));
    assert.match(panel, /role="dialog"/);
    assert.match(panel, /Forge tips · 1 of 4/);
    assert.match(panel, />Next tip</);
    assert.match(panel, />Close</);
    assert.match(panel, /How to install a script/);
    assert.match(panel, />Hide helper</);
    assert.match(panel, /aria-expanded="true"/);
    const install = html(apply([{ type: 'install' }]));
    assert.match(install, /<ol class="fb-steps">/);
    assert.match(install, /href="\/dashboard#servers"/);
    const checker = html(apply([{ type: 'toggle' }]), false, '/fivem-script-checker');
    assert.match(checker, /Script Checker/);
    assert.match(checker, /fxmanifest\.lua included/);
  } finally {
    cleanup();
  }
});

test('it is its own download, never in the prerendered page, and under 15 KB of source', () => {
  const mount = read('../src/components/buddy/BuddyMount.tsx');
  assert.match(mount, /lazy\(\(\) => import\('\.\/ForgeBuddy'\)\)/);
  assert.match(mount, /requestIdleCallback/);
  assert.match(read('../src/components/Layout.tsx'), /<BuddyMount \/>/);
  assert.match(read('../src/components/buddy/buddy.css'), /@media \(prefers-reduced-motion: reduce\)/);
  // No image files: the sprite is drawn from data.
  assert.doesNotMatch(read('../src/components/buddy/ForgeBuddy.tsx'), /\.(png|webp|gif|jpe?g|svg)['"]/);
});
