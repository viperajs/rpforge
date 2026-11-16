import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  INSTRUCTIONS_MAX, abortOnClose, changedText, designReducer, editLabel, editRequest, fitFrame, freeEditsBadge,
  initialDesign, inputBox, newerOnServer, onLoadMessages, pinChip, pinPoint, sendCheck, toCanvas,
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

test('on load the page gets the event the Lua opens it with', () => {
  const events = [
    { opens: false, payload: { action: 'close' } },
    { opens: true, payload: { action: 'open', title: 'Corner Shop', items: [] } },
    { opens: true, payload: { action: 'show' } },
  ];
  assert.deepEqual(onLoadMessages(events), [{ rpforge: 'event', payload: { action: 'open', title: 'Corner Shop', items: [] } }]);
});

test('a page with its own browser preview opens itself: no Lua event is sent', () => {
  assert.deepEqual(onLoadMessages([{ opens: true, payload: { action: 'open' } }], true), []);
});

test('no open event: the page is revealed instead — never an empty screen', () => {
  assert.deepEqual(onLoadMessages([{ opens: false, payload: { action: 'update' } }]), [{ rpforge: 'reveal' }]);
  assert.deepEqual(onLoadMessages([]), [{ rpforge: 'reveal' }]);
  assert.deepEqual(onLoadMessages(null), [{ rpforge: 'reveal' }]);
});

test('the component wires it: open on load, drawer closed, a click picks, one request per edit', () => {
  const source = readFileSync(new URL('../src/components/chat/DesignMode.tsx', import.meta.url), 'utf8');
  assert.ok(source.includes('onLoadMessages(info?.events, preview?.ownPreview)'));
  assert.ok(source.includes('useReducer(designReducer, undefined, initialDesign)'));
  // Use page by default (clicks reach the page, as in the game); in Edit a click picks.
  assert.ok(source.includes('const [interact, setInteract] = useState(true);'));
  assert.ok(source.includes("dispatch({ type: 'picking', on: canEdit && !job && !interact })"));
  assert.ok(source.includes('Use page') && source.includes('> Edit'));
  assert.equal((source.match(/editElement\(/g) || []).length, 1);
  assert.ok(source.includes('Preview of the page only – game logic runs on your server.'));
  assert.ok(!source.includes('FeedbackBar') && !source.includes('bug-reports'));
});
