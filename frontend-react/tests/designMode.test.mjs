import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  HINT_HIDDEN, HINT_IN_GAME, HINT_NOTHING_OPENS, INSTRUCTIONS_MAX, abortOnClose, changedText, designReducer, editLabel,
  editRequest, fitFrame, freeEditsBadge, initialDesign, inputBox, loadPlan, newerOnServer, nextStep, onLoadMessages,
  pinChip, pinPoint, sendCheck, settleView, toCanvas, viewOptions,
  anotherLookLabel, anotherLookRequest, anotherLookShown, anotherLookTitle, versionName,
} from '../src/lib/designMode.ts';

// Design mode (src/lib/designMode.ts): the 1920 × 1080 page fitted into the
// canvas, the picked element's pin over it (one element at a time), the edit
// request, and what the page is sent once it has loaded.
// components/chat/DesignMode.tsx draws it.

const BUTTON = { selector: '#app > button.btn.close-btn', tag: 'button', id: null, classes: ['btn', 'close-btn'],
  text: 'Close', html: '<button class="btn close-btn">Close</button>', file: 'html/index.html' };
const TITLE = { selector: '#app > h1.title', tag: 'h1', id: null, classes: ['title'], text: 'Corner Shop',
  html: '<h1 class="title">Corner Shop</h1>', file: 'html/index.html' };
const ROW = { selector: 'div.items > div.item:nth-of-type(1)', tag: 'div', id: null, classes: ['item'], text: 'Water $5',
  html: '<div class="item">Water $5</div>', file: null };

const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} ≈ ${b}`);

// ─── closing, and a script that moved on the server ──────────────────────────

test('closing cancels a job only while its code is being written', () => {
  // The status line promises it: "closing now cancels it — nothing is charged".
  assert.equal(abortOnClose({ kind: 'edit', checking: false }), true);
  assert.equal(abortOnClose({ kind: 'redesign', checking: false }), true);
  // Past the commit point it finishes on the server: its answer is still read
  // and lands on the files card.
  assert.equal(abortOnClose({ kind: 'edit', checking: true }), false);
  assert.equal(abortOnClose(null), false);
});

test('a version the page does not show is fetched, unless a job of its own is about to bring it', () => {
  assert.equal(newerOnServer(3, 2, false), true);    // a job left running, another tab, a stale history copy
  assert.equal(newerOnServer(1, 2, false), true);    // undone elsewhere
  assert.equal(newerOnServer(2, 2, false), false);
  assert.equal(newerOnServer(3, 2, true), false);
});

test('the stream can be left, and leaving is not reported as a failure', () => {
  const source = readFileSync(new URL('../src/components/chat/DesignMode.tsx', import.meta.url), 'utf8');
  assert.match(source, /abortOnClose\(jobNow\.current\)\) abortRef\.current\?\.abort\(\)/);
  assert.match(source, /if \(outcome\.cancelled\) return;/);
});

// ─── scale math ──────────────────────────────────────────────────────────────

test('the page keeps its 16:9 and is centred, whatever the canvas', () => {
  for (const [w, h] of [[1968, 1128], [1000, 1000], [1600, 500], [3888, 2208]]) {
    const fit = fitFrame(w, h, 24);
    close(fit.width / fit.height, 1920 / 1080);
    close(fit.left * 2 + fit.width, w);
    close(fit.top * 2 + fit.height, h);
    assert.ok(fit.width <= w - 48 + 1e-9 && fit.height <= h - 48 + 1e-9);
  }
  // Width-bound and height-bound canvases.
  assert.equal(fitFrame(1968, 2000, 24).scale, 1);
  assert.equal(fitFrame(1008, 2000, 24).scale, 0.5);
  assert.equal(fitFrame(4000, 588, 24).scale, 0.5);
  // A canvas not measured yet draws nothing.
  assert.equal(fitFrame(0, 0).scale, 0);
});

test('a pin sits on its element at every canvas size', () => {
  // The close button at (1500, 600), 120 × 40 in the 1920 × 1080 page.
  const rect = { x: 1500, y: 600, w: 120, h: 40 };
  for (const [w, h] of [[1968, 1128], [1008, 1000], [1600, 500], [768, 600]]) {
    const fit = fitFrame(w, h, 24);
    const pin = pinPoint(rect, fit);
    close(pin.x, fit.left + 1500 * fit.scale);
    close(pin.y, fit.top + 600 * fit.scale);
    const box = toCanvas(rect, fit);
    close(box.w, 120 * fit.scale);
    close(box.h, 40 * fit.scale);
    // The same spot of the page, as a fraction of the page, at any size.
    close((pin.x - fit.left) / fit.width, 1500 / 1920);
    close((pin.y - fit.top) / fit.height, 600 / 1080);
  }
  // Half size: canvas 1008 × 588 with a 24 px pad → scale 0.5.
  const half = fitFrame(1008, 588, 24);
  assert.deepEqual(pinPoint(rect, half), { x: 24 + 750, y: 24 + 300 });
});

test('a pin on an element at the page\'s edge stays on the page', () => {
  const fit = fitFrame(1008, 588, 24);
  const pin = pinPoint({ x: -50, y: 2000, w: 10, h: 10 }, fit);
  assert.equal(pin.x, fit.left + 12);
  assert.equal(pin.y, fit.top + fit.height - 12);
});

test('the inline input opens beside its pin and never off the canvas', () => {
  assert.deepEqual(inputBox({ x: 100, y: 200 }, 1000, 600, 300, 104), { left: 120, top: 188, width: 300 });
  // Near the right edge: it opens on the pin's left.
  assert.equal(inputBox({ x: 900, y: 200 }, 1000, 600, 300, 104).left, 900 - 20 - 300);
  // Near the bottom: pulled up.
  assert.equal(inputBox({ x: 100, y: 590 }, 1000, 600, 300, 104).top, 600 - 104 - 8);
});

// ─── pins ────────────────────────────────────────────────────────────────────

test('Design mode opens with the developer drawer closed, the chat open and nothing picked', () => {
  const s = initialDesign();
  assert.equal(s.developerOpen, false);
  assert.equal(s.chatOpen, true);
  assert.equal(s.picking, false);
  assert.equal(s.redesignOpen, false);
  assert.deepEqual(s.pins, []);
  assert.equal(designReducer(s, { type: 'developer' }).developerOpen, true);
  assert.equal(designReducer(designReducer(s, { type: 'developer' }), { type: 'developer' }).developerOpen, false);
});

test('one element at a time: clicking another moves the pin there, with the words written so far', () => {
  let s = designReducer(initialDesign(), { type: 'picking', on: true });
  s = designReducer(s, { type: 'pick', element: BUTTON, rect: { x: 1, y: 2, w: 3, h: 4 } });
  assert.equal(s.pins.length, 1);
  assert.equal(s.activePin, s.pins[0].id);
  s = designReducer(s, { type: 'note', id: s.pins[0].id, note: 'make it red' });
  s = designReducer(s, { type: 'pick', element: TITLE, rect: null });
  assert.equal(s.pins.length, 1);
  assert.equal(s.pins[0].element, TITLE);
  assert.equal(s.pins[0].note, 'make it red');                     // a mis-click doesn't lose the words
  assert.equal(s.activePin, s.pins[0].id);
  // The same element again keeps its pin.
  const again = designReducer(s, { type: 'pick', element: TITLE, rect: { x: 9, y: 9, w: 9, h: 9 } });
  assert.equal(again.pins[0].id, s.pins[0].id);
  assert.deepEqual(again.pins[0].rect, { x: 9, y: 9, w: 9, h: 9 });
  assert.equal(pinChip(TITLE), "h1 · 'Corner Shop'");
  assert.equal(pinChip(ROW, 2), "2 · div · 'Water $5'");
  assert.equal(pinChip({ tag: 'section', text: '' }), 'section');
  // Cancelling (Esc on an empty input) removes it.
  assert.deepEqual(designReducer(again, { type: 'remove', id: again.pins[0].id }).pins, []);
});

test('rects from the frame move the pins; while an edit runs nothing changes them', () => {
  let s = designReducer(initialDesign(), { type: 'pick', element: BUTTON, rect: null });
  const id = s.pins[0].id;
  s = designReducer(s, { type: 'rects', rects: { [id]: { x: 5, y: 6, w: 7, h: 8 }, other: null } });
  assert.deepEqual(s.pins[0].rect, { x: 5, y: 6, w: 7, h: 8 });
  s = designReducer(s, { type: 'note', id, note: 'red' });
  s = designReducer(s, { type: 'sending' });
  assert.equal(s.pins[0].status, 'working');
  assert.equal(designReducer(s, { type: 'remove', id }).pins.length, 1);
  assert.equal(designReducer(s, { type: 'note', id, note: 'blue' }).pins[0].note, 'red');
  assert.equal(designReducer(s, { type: 'pick', element: TITLE, rect: null }).pins[0].element, BUTTON);
  assert.equal(designReducer(s, { type: 'picking', on: true }).picking, false);
  // Delivered: the pins are done. Failed: they wait for a retry.
  assert.deepEqual(designReducer(s, { type: 'sent' }).pins, []);
  assert.equal(designReducer(s, { type: 'failed' }).pins[0].status, 'ready');
});

// ─── one request, one charge ─────────────────────────────────────────────────

/** Pins as the API takes them (Design mode itself sends one). */
function pinned(...notes) {
  return [BUTTON, TITLE, ROW].slice(0, notes.length).map((element, i) => ({
    id: `pin-${i + 1}`, element, rect: null, note: notes[i], status: 'ready',
  }));
}

test('an edit is one request at the price shown', () => {
  let s = designReducer(initialDesign(), { type: 'pick', element: BUTTON, rect: null });
  s = designReducer(s, { type: 'note', id: s.pins[0].id, note: ' make it red ' });
  assert.deepEqual(editRequest(s.pins, '', 3, 0), {
    pins: [{ element: BUTTON, instruction: 'make it red' }], instruction: '', base_version: 3, expected_credits: 0,
  });
  assert.equal(editRequest(s.pins, '', 3, 1).expected_credits, 1);
});

test('the API takes several pins in ONE request at ONE price', () => {
  const pins = pinned('make it red', 'bigger', ' ');
  const body = editRequest(pins, '  keep the font  ', 4, 1);
  assert.deepEqual(Object.keys(body).sort(), ['base_version', 'expected_credits', 'instruction', 'pins']);
  assert.equal(body.pins.length, 3);
  assert.deepEqual(body.pins.map((p) => p.element.selector), [BUTTON.selector, TITLE.selector, ROW.selector]);
  assert.deepEqual(body.pins.map((p) => p.instruction), ['make it red', 'bigger', '']);
  assert.equal(body.instruction, 'keep the font');
  assert.equal(body.base_version, 4);
  assert.equal(body.expected_credits, 1);                        // one credit for all three, not three
  assert.equal(editRequest(pins, '', 1, 0).expected_credits, 0);  // or one free edit
  assert.equal(editLabel(1, 0, 3), 'Edit 3 elements · 1 credit');
  assert.equal(editLabel(0, 2, 3), 'Edit 3 elements · Free (2 left)');
  assert.equal(editLabel(0, 2), 'Edit element · Free (2 left)');
});

test('what a send still needs', () => {
  assert.deepEqual(sendCheck([], 'make it red'), { ok: false, reason: 'Click the part of the page to change.' });
  assert.deepEqual(sendCheck(pinned(''), ''), { ok: false, reason: 'Describe the change.' });
  assert.deepEqual(sendCheck(pinned('red', ''), ''), { ok: false, reason: 'Describe the change for pin 2.' });
  // The chat's words go for every pin without its own.
  assert.deepEqual(sendCheck(pinned('red', ''), 'bigger'), { ok: true });
  assert.deepEqual(sendCheck(pinned('red', 'bigger'), ''), { ok: true });
  assert.equal(sendCheck(pinned('x'.repeat(INSTRUCTIONS_MAX), 'bigger'), '').ok, false);
});

test('sendCheck: each instruction and all of them stay under the server caps (GET /limits)', () => {
  assert.equal(sendCheck(pinned('x'.repeat(2001)), '').ok, false);
  assert.equal(sendCheck(pinned('x'.repeat(2000)), '').ok, true);
  assert.deepEqual(sendCheck(pinned('x'.repeat(100)), '', { each: 50, total: 4000 }),
    { ok: false, reason: 'Keep each instruction under 50 characters.' });
  assert.equal(sendCheck(pinned('x'.repeat(100), 'y'.repeat(100)), '', { each: 200, total: 150 }).ok, false);
  assert.equal(sendCheck(pinned('😀'.repeat(50)), '', { each: 50, total: 4000 }).ok, true);  // code points
});

test('the toolbar badge and the result line', () => {
  assert.equal(freeEditsBadge(2, 0), 'Element edits: 2 free left');
  assert.equal(freeEditsBadge(0, 1), 'Element edits: 1 credit each');
  assert.equal(changedText(['html/style.css: the close button is red.', 'html/script.js: the title is bigger']),
    'Changed: the close button is red; the title is bigger.');
  assert.equal(changedText([]), 'Changed the page.');
});

// ─── the page on load ────────────────────────────────────────────────────────
// Since 2026-11-23 the backend gives every message a role (state / screen /
// close) and lists the screens, and the page is shown by a plan of steps
// (loadPlan). Until then Design mode sent one "opener" on load — for a HUD
// that was its settings menu, never the HUD. onLoadMessages is that contract,
// kept for a backend from before (events without roles).

const ev = (role, payload, extra = {}) => ({ opens: false, role, payload, ...extra });
const sent = (step) => step.send.map((m) => (m.rpforge === 'event' ? m.payload.action ?? m.payload.type : 'reveal'));

// The repo's resources as the backend gives them (backend tests UiMessagesCorpusTest).
const HUD = {           // generated/rpf_hud: rings and a speedometer, a settings menu on /hud
  events: [ev('state', { action: 'settings' }), ev('state', { action: 'visible' }), ev('state', { action: 'stats' }),
    ev('state', { action: 'seatbelt' }), ev('screen', { action: 'openMenu' }, { screen: '/hud' }),
    ev('close', { action: 'closeMenu' })],
  screens: [{ label: '/hud', events: [4] }],
};
const HUD2 = {          // hud2.zip: the whole HUD; settings, pause and a notification one click away
  events: [ev('state', { type: 'layout' }), ev('state', { type: 'config' }), ev('state', { type: 'update' }),
    ev('state', { type: 'vehicle' }), ev('screen', { type: 'notify' }, { screen: 'Notification' }),
    ev('screen', { type: 'open', panel: 'settings' }, { screen: 'Settings' }),
    ev('screen', { type: 'open', panel: 'pause' }, { screen: 'Pause' }), ev('close', { type: 'close' })],
  screens: [{ label: 'Notification', events: [4] }, { label: 'Settings', events: [5, 2] }, { label: 'Pause', events: [6, 2] }],
};
const MONEY = {         // docs/hud-audit/original: cash and bank, no screen
  events: [ev('state', { action: 'config' }), ev('state', { action: 'show' }), ev('state', { action: 'money' }),
    ev('close', { action: 'hide' })],
  screens: [],
};
const MDT = {           // generated/rpf_mdt: a screen on /mdt; its search gets the server's rows
  events: [ev('screen', { action: 'open' }, { screen: '/mdt' }), ev('close', { action: 'close' })],
  screens: [{ label: '/mdt', events: [0] }],
};
const SHOP = MDT;       // the corner shop and the heists' minigames have the same shape
const PHONE = {         // luckybet.zip: its own browser preview, an open screen, state it gets while open
  events: [ev('state', { type: 'crash' }), ev('state', { type: 'feed' }),
    ev('screen', { type: 'open' }, { screen: 'Main screen' }), ev('close', { type: 'close' })],
  screens: [{ label: 'Main screen', events: [2] }],
};

test('Auto: a HUD opens in game — its state — and its menu only if nothing shows', () => {
  const plan = loadPlan(HUD, false);
  assert.deepEqual(plan.map((s) => [s.mode, s.fresh, s.check]), [['game', true, true], ['game', false, true],
    ['game', false, false]]);
  assert.deepEqual(sent(plan[0]), ['settings', 'visible', 'stats', 'seatbelt']);        // never the menu first
  assert.deepEqual(sent(plan[1]), ['openMenu']);                                        // on top of the state
  assert.deepEqual(sent(plan[2]), ['reveal']);
  assert.equal(plan[2].hint, HINT_HIDDEN);
  assert.deepEqual(sent(loadPlan(HUD2, false)[0]), ['layout', 'config', 'update', 'vehicle']);
  assert.deepEqual(sent(loadPlan(MONEY, false)[0]), ['config', 'show', 'money']);
  assert.ok(!sent(loadPlan(HUD2, false)[0]).includes('close'));                        // a closer never goes by itself
});

test('Auto: a shop, an MDT or a minigame opens on its screen', () => {
  for (const info of [MDT, SHOP]) {
    const plan = loadPlan(info, false);
    assert.deepEqual(plan.map((s) => [s.mode, s.fresh]), [['game', true], ['game', false]]);
    assert.deepEqual(sent(plan[0]), ['open']);
    assert.ok(plan[0].check);
  }
});

test('Auto: a phone with its own preview opens on it when its state shows nothing', () => {
  const plan = loadPlan(PHONE, true);
  assert.deepEqual(plan.map((s) => [s.mode, s.fresh]), [['game', true], ['own', true], ['game', true], ['game', false]]);
  assert.deepEqual(sent(plan[0]), ['crash', 'feed']);
  assert.deepEqual(sent(plan[1]), []);                                                  // the page's own sample data
  assert.deepEqual(sent(plan[2]), ['crash', 'feed', 'open']);                           // a fresh frame, the state again
  // With no state at all it goes to its own preview first, as before.
  assert.deepEqual(loadPlan({ events: [PHONE.events[2]], screens: [{ label: 'Main screen', events: [0] }] }, true)[0].mode, 'own');
});

test('Auto: nothing the Lua sends could be read — the hidden parts, said so', () => {
  const plan = loadPlan({ events: [ev('close', { action: 'close' })], screens: [] }, false);
  assert.deepEqual(plan.map((s) => [s.mode, s.fresh, sent(s)]), [['game', true, ['reveal']]]);
  assert.equal(plan[0].hint, HINT_NOTHING_OPENS);
  assert.equal(nextStep(plan, 0), null);
});

test('a screen opens on top of the state, as in the game; the other views', () => {
  const settings = loadPlan(HUD2, false, 'screen:Settings');
  assert.deepEqual(sent(settings[0]), ['layout', 'config', 'update', 'vehicle', 'open', 'update']);
  assert.equal(settings[0].send[4].payload.panel, 'settings');
  assert.equal(settings[1].hint, HINT_HIDDEN);
  assert.deepEqual(sent(loadPlan(HUD2, false, 'screen:Pause')[0]).slice(-2), ['open', 'update']);
  const game = loadPlan(HUD, false, 'game');
  assert.deepEqual(sent(game[0]), ['settings', 'visible', 'stats', 'seatbelt']);
  assert.deepEqual([sent(game[1]), game[1].hint], [[], HINT_IN_GAME]);                 // nothing revealed in game
  assert.deepEqual(loadPlan(PHONE, true, 'own').map((s) => [s.mode, s.fresh]), [['own', true], ['own', false]]);
  assert.equal(loadPlan(PHONE, true, 'own')[0].send.length, 0);
});

test('the Screen control lists Auto, In game, each screen and the page\'s own preview', () => {
  assert.deepEqual(viewOptions(HUD2, false).map((o) => o.label), ['Auto', 'In game', 'Notification', 'Settings', 'Pause']);
  assert.deepEqual(viewOptions(PHONE, true).map((o) => o.value),
    ['auto', 'game', 'screen:Main screen', 'own']);
  assert.deepEqual(viewOptions(MDT, false).map((o) => o.label), ['Auto', '/mdt']);       // no state: no In game
  assert.deepEqual(viewOptions(null, false).map((o) => o.label), ['Auto']);
});

test('the pick survives a reload — and falls back to Auto when the page no longer has it', () => {
  assert.equal(settleView('screen:Pause', HUD2, false), 'screen:Pause');
  const edited = { ...HUD2, screens: HUD2.screens.filter((s) => s.label !== 'Pause') };
  assert.equal(settleView('screen:Pause', edited, false), 'auto');
  assert.deepEqual(sent(loadPlan(edited, false, 'screen:Pause')[0]), sent(loadPlan(edited, false)[0]));
  assert.equal(settleView('own', HUD, false), 'auto');
  assert.equal(settleView('game', MDT, false), 'auto');
  // The component keeps the pick across an edit, Undo, a restore and "Reload the page":
  // only the Screen control sets it, and new files start the pick from its first step.
  const source = readFileSync(new URL('../src/components/chat/DesignMode.tsx', import.meta.url), 'utf8');
  assert.equal((source.match(/setView\(/g) || []).length, 1);
  assert.ok(source.includes("trackEvent('action', 'Design mode: screen')"));
  assert.ok(source.includes('loadPlan(info, pageOwn, view)'));
  assert.ok(source.includes('<Icon name="history" /> Reload the page') && source.includes('restart()'));
});

test('a backend from before (no roles): one opener on load, as it was', () => {
  const events = [
    { opens: false, payload: { action: 'close' } },
    { opens: true, payload: { action: 'open', title: 'Corner Shop', items: [] } },
    { opens: true, payload: { action: 'show' } },
  ];
  assert.deepEqual(onLoadMessages(events), [{ rpforge: 'event', payload: { action: 'open', title: 'Corner Shop', items: [] } }]);
  assert.deepEqual(onLoadMessages([{ opens: true, payload: { action: 'open' } }], true), []);
  assert.deepEqual(onLoadMessages([{ opens: false, payload: { action: 'update' } }]), [{ rpforge: 'reveal' }]);
  assert.deepEqual(onLoadMessages([]), [{ rpforge: 'reveal' }]);
  assert.deepEqual(onLoadMessages(null), [{ rpforge: 'reveal' }]);
  const legacy = loadPlan({ events }, false);
  assert.deepEqual(legacy.map((s) => [s.mode, sent(s)]), [['game', ['open']], ['game', ['reveal']]]);
  assert.deepEqual(loadPlan({ events }, true).map((s) => s.mode), ['own', 'own']);
  assert.deepEqual(loadPlan({ events: [events[0]] }, false).map((s) => [sent(s), s.hint]), [[['reveal'], HINT_NOTHING_OPENS]]);
  assert.deepEqual(viewOptions({ events }, true).map((o) => o.label), ['Auto', "Page's own preview"]);
});

test('the component wires it: shown by the plan, drawer closed, a click picks, one request per edit', () => {
  const source = readFileSync(new URL('../src/components/chat/DesignMode.tsx', import.meta.url), 'utf8');
  assert.ok(source.includes('useReducer(designReducer, undefined, initialDesign)'));
  // Use page by default (clicks reach the page, as in the game); in Edit a click picks.
  assert.ok(source.includes('const [interact, setInteract] = useState(true);'));
  assert.ok(source.includes("dispatch({ type: 'picking', on: canEdit && !job && !interact })"));
  assert.ok(source.includes('Use page') && source.includes('> Edit'));
  assert.equal((source.match(/editElement\(/g) || []).length, 1);
  assert.ok(source.includes('Preview of the page only – game logic runs on your server.'));
  assert.ok(!source.includes('FeedbackBar') && !source.includes('bug-reports'));
  // The page runs the way the step says, and a step that shows nothing hands on.
  assert.ok(source.includes('assemblePreview(files, resource, { callbacks, mode, fontCss })'));
  // The frame loads once the Lua's answers and the page's fonts are in.
  assert.ok(source.includes('&& fonts.ready'));
  assert.ok(source.includes('nextStep(planRef.current, stepRef.current)'));
  // The Screen control is in both layouts.
  assert.equal((source.match(/\{screenControl\}/g) || []).length, 2);
});

// "Try another look" (design variety, 2026-12-11): the redesign endpoint with
// another_look, at UI_REDESIGN_CREDITS, on a page built on the UI kit only.
const LOOK = { theme: 'minimal', variants: { panel: 'grid' }, accent: null, speedo: null, label: 'CLEAN MINIMAL · CARD GRID' };

test('another look: shown on a kit page a new design can work on, never on any other', () => {
  assert.equal(anotherLookShown({ look: LOOK, redesign: 'redesign' }), true);
  assert.equal(anotherLookShown({ look: LOOK, redesign: 'restyle' }), true);
  assert.equal(anotherLookShown({ look: LOOK, redesign: null }), false);       // too large for any new design
  assert.equal(anotherLookShown({ look: null, redesign: 'redesign' }), false); // not built on the kit
  assert.equal(anotherLookShown({ redesign: 'redesign' }), false);             // a backend from before
  assert.equal(anotherLookShown(null), false);
});

test('another look: its label names the price, its title what changes', () => {
  assert.equal(anotherLookLabel(2), 'Try another look · 2 credits');
  assert.equal(anotherLookLabel(1), 'Try another look · 1 credit');
  assert.match(anotherLookTitle(LOOK, 'redesign'), /theme and layout.*Now: CLEAN MINIMAL · CARD GRID\./);
  assert.match(anotherLookTitle(LOOK, 'restyle'), /too big to rearrange, so its layout stays/);
});

test('another look: one request to the redesign endpoint at the price shown', () => {
  assert.deepEqual(anotherLookRequest(3, 2), { note: '', base_version: 3, expected_credits: 2, another_look: true });
  assert.deepEqual(anotherLookRequest(1, 2, '  calmer  '), { note: 'calmer', base_version: 1, expected_credits: 2,
    another_look: true });
  const source = readFileSync(new URL('../src/components/chat/DesignMode.tsx', import.meta.url), 'utf8');
  assert.ok(source.includes('anotherLookRequest(version, info.redesign_credits)'));
  assert.ok(source.includes('anotherLookShown(info)'));
  assert.equal((source.match(/redesignUi\(/g) || []).length, 1);   // the same job, the same endpoint
});

test('another look: the versions list names the look', () => {
  assert.equal(versionName({ kind: 'ui_redesign', instruction: 'Another look: PAPER · LIST + DETAIL' }),
    'Another look: PAPER · LIST + DETAIL');
  assert.equal(versionName({ kind: 'ui_redesign', instruction: 'Another look: FROST (colours only: this UI is too big to rearrange)\ncalmer' }),
    'Another look: FROST (colours only: this UI is too big to rearrange)');
  assert.equal(versionName({ kind: 'ui_redesign', instruction: 'darker' }), 'New design');
  assert.equal(versionName({ kind: 'ui_edit', instruction: 'Another look: X' }), 'Element edit');
  assert.equal(versionName({ kind: 'original', instruction: null }), 'Generated');
});
