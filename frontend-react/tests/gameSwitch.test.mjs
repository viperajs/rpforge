import test, { after, before } from 'node:test';
import assert from 'node:assert/strict';
import { createElement } from 'react';
import {
  GTA5, SIXM, SIXM_FRAMEWORK, chatPlatform, gameLocked, gameShown, isSixm, mismatchFrom, modeFor, readTiers, turnTarget,
} from '../src/lib/platform.ts';
import { outcomeOf } from '../src/lib/buddyBus.ts';
import { outcomeBubble } from '../src/lib/forgeBuddy.ts';
import { createConversation } from '../src/lib/chat.ts';
import { planFrameworkConflict } from '../src/lib/plan.ts';
import { elements, renderer, textOf } from './render.mjs';

// The game switch (docs/handoff/gta6-sixm.md, section 4): only for an account
// GET /models/tiers names the games for; everyone else has today's page.

const TIERS = {
  standard: { label: 'Standard', credits: 1, trial: true, fix: [{ max_bytes: 60000, credits: 1 }] },
  plus: { label: 'Pro', credits: 2, recommended: true, convert_credits: 4 },
  pro: { label: 'RPForge 2.0', credits: 8 },
};
const NEW_GAME = /gta\s*(?:6|vi\b)|sixm/i;

let r;
before(async () => { r = await renderer(); });
after(() => r?.close());

// ── What the server says, and what a turn carries ────────────────────────────

test('an answer without games is the tiers as they are, and no switch', () => {
  const read = readTiers(TIERS);
  assert.deepEqual(read, { tiers: TIERS, games: [] });
  assert.equal(gameShown(read.games, GTA5), false);
});

test('the games are taken off the tiers, and turn the switch on', () => {
  const read = readTiers({ ...TIERS, platforms: [GTA5, SIXM] });
  assert.deepEqual(read, { tiers: TIERS, games: [GTA5, SIXM] });
  assert.equal(gameShown(read.games, GTA5), true);
});

test('a game this page does not know is no choice', () => {
  for (const platforms of [['gta5-fivem'], ['gta5-fivem', 'gta7'], 'gta6-sixm', null, 7]) {
    assert.deepEqual(readTiers({ ...TIERS, platforms }).games, [], JSON.stringify(platforms));
  }
});

test('a GTA V turn carries its framework and no new field', () => {
  assert.deepEqual(turnTarget(GTA5, 'ESX'), { framework: 'ESX' });
});

test('a turn for the other game carries the platform and leaves the framework out', () => {
  assert.deepEqual(turnTarget(SIXM, 'ESX'), { platform: 'gta6-sixm' });
});

test('a new chat is created with its framework, or without one for the other game', async () => {
  const sent = [];
  const real = globalThis.fetch;
  globalThis.fetch = async (url, init) => { sent.push(JSON.parse(init.body)); return Response.json({ id: 1 }); };
  try {
    await createConversation('ESX', 'standard');
    await createConversation(null, 'standard');
  } finally { globalThis.fetch = real; }
  assert.deepEqual(sent, [{ framework: 'ESX', model: 'standard' }, { model: 'standard' }]);
});

test('a chat is for GTA V unless the server says otherwise', () => {
  assert.equal(chatPlatform(undefined), GTA5);
  assert.equal(chatPlatform('gta5-fivem'), GTA5);
  assert.equal(chatPlatform('something'), GTA5);
  assert.equal(chatPlatform('gta6-sixm'), SIXM);
});

test('a chat of the other game shows it even after the account lost it', () => {
  assert.equal(gameShown([], SIXM), true);
});

test('a chat with a saved message keeps its game; a new or refused one does not', () => {
  const saved = [{ id: 12 }];
  const local = [{ id: -1735140000000 }];           // lib/chat localMessage: only in the browser
  assert.equal(gameLocked(3, saved), true);
  assert.equal(gameLocked(null, []), false);
  assert.equal(gameLocked(null, local), false);
  assert.equal(gameLocked(3, local), false);
});

test('Convert and Fix are GTA V modes', () => {
  for (const mode of ['build', 'convert', 'fix']) {
    assert.equal(modeFor(GTA5, mode), mode);
    assert.equal(modeFor(SIXM, mode), 'build');
  }
});

test('a result is told by the framework the server names for it', () => {
  assert.equal(isSixm(SIXM_FRAMEWORK), true);
  for (const fw of ['QBCore', 'ESX', 'Qbox', 'Standalone', '', null, undefined]) assert.equal(isSixm(fw), false);
});

// ── The switch ───────────────────────────────────────────────────────────────

const switchProps = { value: GTA5, locked: false, disabled: false, onPick: () => {} };
const buttons = (tree) => elements(tree).filter((e) => e.type === 'button');

test('the switch names both games, marks the picked one and picks the other', async () => {
  const { default: GameSwitch } = await r.load('/src/components/chat/GameSwitch.tsx');
  const picked = [];
  const [five, six] = buttons(GameSwitch({ ...switchProps, onPick: (g) => picked.push(g) }));
  assert.deepEqual([textOf(five), textOf(six)], ['GTA V', 'GTA VI']);
  assert.deepEqual([five.props['aria-pressed'], six.props['aria-pressed']], [true, false]);
  assert.ok(!six.props.disabled);
  six.props.onClick();
  assert.deepEqual(picked, [SIXM]);
});

test('a chat that has its game shows it and cannot change it', async () => {
  const { default: GameSwitch } = await r.load('/src/components/chat/GameSwitch.tsx');
  for (const value of [GTA5, SIXM]) {
    const picked = [];
    const tree = GameSwitch({ ...switchProps, value, locked: true, onPick: (g) => picked.push(g) });
    const shown = buttons(tree).find((b) => b.props['aria-pressed']);
    const other = buttons(tree).find((b) => !b.props['aria-pressed']);
    assert.equal(textOf(shown), value === GTA5 ? 'GTA V' : 'GTA VI');
    assert.equal(other.props.disabled, true);
    buttons(tree).forEach((b) => b.props.onClick());
    assert.deepEqual(picked, []);
    assert.match(textOf(tree), /new chat/i);          // it says how to get the other one
  }
});

test('nothing can be picked while a turn runs', async () => {
  const { default: GameSwitch } = await r.load('/src/components/chat/GameSwitch.tsx');
  assert.ok(buttons(GameSwitch({ ...switchProps, disabled: true })).every((b) => b.props.disabled));
});

test('the switch has no logo, and never says anyone approved it', async () => {
  const mod = await r.load('/src/components/chat/GameSwitch.tsx');
  const html = [
    r.html(mod.default, switchProps), r.html(mod.default, { ...switchProps, value: SIXM, locked: true }),
    r.html(mod.GameIntro, {}),
  ].join('');
  assert.doesNotMatch(html, /<img|<svg|background-image/);
  assert.doesNotMatch(html, /official|approved|partner|endorse|Rockstar|Take-Two/i);
});

// ── The composer ─────────────────────────────────────────────────────────────

async function composer(props) {
  const [{ default: Composer }, { ToastProvider }] = await Promise.all([
    r.load('/src/components/chat/Composer.tsx'), r.load('/src/lib/toast.tsx')]);
  const noop = () => {};
  const el = createElement(Composer, {
    mode: 'build', onMode: noop, framework: 'ESX', onFramework: noop, tier: 'standard', onTier: noop, tiers: TIERS,
    planOn: false, onPlanOn: noop, plansLeft: 5, text: 'a coffee stand', onText: noop, hasBuild: false, hasFix: false,
    busy: false, paidLocked: false, blocked: false, signedIn: true, onSend: async () => true, onConvert: async () => true,
    onFix: async () => true, ...props,
  });
  return r.html(ToastProvider, { children: el });
}
const shows = (html) => ({
  chips: html.includes('aria-label="Framework"'),
  convert: />\s*Convert\s*<\/button>/.test(html),
  fix: />\s*Fix\s*<\/button>/.test(html),
  screenshot: html.includes('Screenshot'),
});
const game = (value) => ({ value, locked: false, onPick: () => {} });

test('without the switch the composer has every control and not a word of another game', async () => {
  const html = await composer({});
  assert.deepEqual(shows(html), { chips: true, convert: true, fix: true, screenshot: true });
  assert.doesNotMatch(html, NEW_GAME);
  assert.doesNotMatch(html, /game-switch|GTA V/);
  assert.equal(await composer({ game: null }), html);
});

test('on GTA V the switch sits above the framework chips and the rest is the same, byte for byte', async () => {
  const { default: GameSwitch } = await r.load('/src/components/chat/GameSwitch.tsx');
  const own = r.html(GameSwitch, switchProps);
  assert.match(own, /GTA VI/);
  assert.equal(await composer({ game: game(GTA5) }), own + await composer({}));
});

test('on the other game the framework chips, Convert, Fix and screenshots are gone', async () => {
  const html = await composer({ game: game(SIXM) });
  assert.deepEqual(shows(html), { chips: false, convert: false, fix: false, screenshot: false });
  for (const fw of ['QBCore', 'ESX', 'Qbox', 'Standalone']) assert.ok(!html.includes(fw), fw);
  assert.match(html, /Generate · 1 credit/);
  assert.match(html, /aria-label="Model"/);
});

test('a plan for the other game is never compared with a framework', () => {
  assert.equal(planFrameworkConflict('ESX', 'QBCore'), 'ESX');
  assert.equal(planFrameworkConflict('ESX', null), null);
  assert.equal(planFrameworkConflict(null, null, 'Framework: ESX\nA shop'), null);
});

// ── A result ─────────────────────────────────────────────────────────────────

test('a resource for the other game has no Deploy and no Design mode; its download stays', async () => {
  const { default: FilesCard } = await r.load('/src/components/chat/FilesCard.tsx');
  const { ToastProvider } = await r.load('/src/lib/toast.tsx');
  const files = [{ name: 'main.lua', language: 'lua', content: 'x = 1' },
    { name: 'ui/index.html', language: 'html', content: '<div>hi</div>' }];
  const card = (framework) => r.html(ToastProvider, {
    children: createElement(FilesCard, { files, title: 'Coffee stand', generationId: 7, framework }) });
  assert.match(card('QBCore'), /Deploy/);
  assert.match(card('QBCore'), /Open Design mode/);
  const html = card(SIXM_FRAMEWORK);
  assert.doesNotMatch(html, /Deploy|Design mode/);
  assert.match(html, /Download \.zip/);
});

test('Forge sends a finished build for the other game to its README, not to the FiveM steps', () => {
  const done = { type: 'done', chat_message: { kind: 'build' } };
  assert.deepEqual(outcomeOf('build', done, 1), { result: 'done', kind: 'build', credits: 1 });
  assert.equal(outcomeBubble(outcomeOf('build', done, 1)).install, true);
  const bubble = outcomeBubble(outcomeOf('build', done, 1, true));
  assert.equal(bubble.install, undefined);
  assert.match(bubble.text, /README/);
  assert.equal(outcomeBubble(outcomeOf('plan', { type: 'done' }, 0, true)).text,
    outcomeBubble(outcomeOf('plan', { type: 'done' }, 0)).text);
});

// ── 409 platform_mismatch ────────────────────────────────────────────────────

const DETAIL = {
  error: 'platform_mismatch', picked: GTA5, found: SIXM,
  message: 'Your description is for the other game. Switch the game or change the request. Nothing was charged.',
};

test('a platform_mismatch refusal is read; nothing else is', () => {
  assert.deepEqual(mismatchFrom(409, DETAIL), { message: DETAIL.message, found: SIXM });
  assert.equal(mismatchFrom(400, DETAIL), null);
  assert.equal(mismatchFrom(409, { ...DETAIL, error: 'framework_mismatch' }), null);
  assert.equal(mismatchFrom(409, { ...DETAIL, found: 'gta7' }), null);
  assert.equal(mismatchFrom(409, { ...DETAIL, message: undefined }), null);
  assert.equal(mismatchFrom(409, null), null);
});

test('the notice says the server\'s message and its button switches the game', async () => {
  const { GameMismatch } = await r.load('/src/components/chat/GameSwitch.tsx');
  for (const [found, current, label] of [[SIXM, GTA5, 'Switch to GTA VI'], [GTA5, SIXM, 'Switch to GTA V']]) {
    const picked = [];
    const tree = GameMismatch({ notice: { message: DETAIL.message, found }, current, locked: false, onSwitch: (g) => picked.push(g) });
    assert.match(textOf(tree), new RegExp(DETAIL.message.slice(0, 40)));
    const [button, ...more] = buttons(tree);
    assert.equal(more.length, 0);
    assert.equal(textOf(button), label);
    button.props.onClick();
    assert.deepEqual(picked, [found]);
  }
});

test('in a chat that has its game the button starts a new chat, and says so', async () => {
  const { GameMismatch } = await r.load('/src/components/chat/GameSwitch.tsx');
  const tree = GameMismatch({ notice: { message: DETAIL.message, found: SIXM }, current: GTA5, locked: true, onSwitch: () => {} });
  assert.equal(textOf(buttons(tree)[0]), 'Start a GTA VI chat');
});

test('once that game is picked the notice has no button left', async () => {
  const { GameMismatch } = await r.load('/src/components/chat/GameSwitch.tsx');
  const tree = GameMismatch({ notice: { message: DETAIL.message, found: SIXM }, current: SIXM, locked: false, onSwitch: () => {} });
  assert.equal(buttons(tree).length, 0);
});

// ── The public pages ─────────────────────────────────────────────────────────

test('no public page says a word of the other game', async () => {
  const { render, routes } = await r.load('/src/prerender.tsx');
  assert.ok(routes.some((p) => p.path === '/scriptforge'));
  for (const page of routes) {
    assert.doesNotMatch(render(page.path) + JSON.stringify(page), NEW_GAME, page.path);
  }
});
