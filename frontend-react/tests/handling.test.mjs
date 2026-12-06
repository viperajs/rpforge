import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  APPROX_KMH_PER_FLAT_VEL, CHECKS, DRIVETRAINS, HANDLING_CREDITS, HANDLING_FAQ, HANDLING_PATH, HANDLING_SEO, HONESTY,
  KMH_PER_MPH, MAX_HANDLING_BYTES, MAX_VEHICLES_BYTES, NEVER_TUNED, NOTE_MAX_CHARS, PRESETS, SLIDERS, TOP_SPEED_KMH,
  TUNED_GROUPS, TUNE_PRICE, adjustedText, changesText, checkErrorMessage, countedFindings, defaultForm, defaultPick, fileProblem,
  formProblem, fromBase64, handlingFaqJsonLd, installNotes, itemLine, manifestLines, noteFindings, noteLength, sizeText,
  sliderWord, speedText, summaryText, textBytes, toBase64, topSpeedHint, topSpeedLine, topSpeedProblem, topSpeedValue,
  tuneBody, tuneErrorMessage, tuneResult, tuneStatus, handlingFaq, tunePrice,
} from '../src/lib/handling.ts';
import { DEFAULT_LIMITS } from '../src/lib/limits.ts';
import { PUBLIC_PATHS } from '../src/lib/routes.ts';

// The Handling Tuner's pure half (src/lib/handling.ts): what the page checks
// before it sends, what it says about a check and a tune, and its copy.

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const META = read('../../backend/handling_meta.py');
const TUNE = read('../../backend/handling_tune.py');
const TIERS = read('../../backend/model_tiers.py');
const PAGE = read('../src/pages/HandlingTuner.tsx');
const LIB = read('../src/lib/handling.ts');

const item = (over = {}) => ({
  name: 'SULTANX', line: 5, class: 'car', tunable: true, why_not: null, editable: 40, gears: 6, drivetrain: 'AWD',
  approx_top_speed_kmh: 186, models: null, ...over,
});

test('the limits, the price and the rule of thumb mirror the backend', () => {
  assert.match(META, /^MAX_HANDLING_BYTES = 300_000$/m);
  assert.match(META, /^MAX_VEHICLES_BYTES = 1_000_000$/m);
  assert.match(META, /^APPROX_KMH_PER_FLAT_VEL = 1\.2$/m);
  assert.match(META, /^KMH_PER_MPH = 1\.609344$/m);
  assert.match(TIERS, /^HANDLING_CREDITS = 1$/m);
  assert.match(TIERS, /^HANDLING_NOTE_MAX_CHARS = 500$/m);
  assert.match(TUNE, /^TOP_SPEED_KMH = \(40\.0, 400\.0\)$/m);
  assert.equal(MAX_HANDLING_BYTES, 300_000);
  assert.equal(MAX_VEHICLES_BYTES, 1_000_000);
  assert.equal(APPROX_KMH_PER_FLAT_VEL, 1.2);
  assert.equal(KMH_PER_MPH, 1.609344);
  assert.equal(HANDLING_CREDITS, 1);
  assert.equal(NOTE_MAX_CHARS, 500);
  assert.deepEqual([...TOP_SPEED_KMH], [40, 400]);
  // What the page counts to until GET /limits has answered.
  assert.equal(DEFAULT_LIMITS.handling_meta_bytes, MAX_HANDLING_BYTES);
  assert.equal(DEFAULT_LIMITS.handling_note_chars, NOTE_MAX_CHARS);
});

test('the form offers the backend\'s presets, sliders and drivetrains, by the same keys and names', () => {
  const presets = [...TUNE.slice(TUNE.indexOf('PRESETS = {'), TUNE.indexOf('\n}\n', TUNE.indexOf('PRESETS = {')))
    .matchAll(/^    "(\w+)": \("([^"]+)"/gm)].map((m) => [m[1], m[2]]);
  assert.deepEqual(PRESETS.map((p) => [p.key, p.label]), presets);
  assert.deepEqual(PRESETS.map((p) => p.label),
    ['Realistic RP', 'Sport', 'Super', 'Drift', 'Drag', 'Off-road', 'Police', 'Heavy']);
  const sliders = [...TUNE.slice(TUNE.indexOf('SLIDERS = {'), TUNE.indexOf('\n}\n', TUNE.indexOf('SLIDERS = {')))
    .matchAll(/^    "(\w+)": \("([^"]+)", "([^"]+)", "([^"]+)"\)/gm)].map((m) => m.slice(1, 5));
  assert.deepEqual(SLIDERS.map((s) => [s.key, s.label, s.less, s.more]), sliders);
  assert.equal(sliders.length, 5);
  const drivetrains = [...TUNE.slice(TUNE.indexOf('DRIVETRAINS = {'), TUNE.indexOf('\n}\n', TUNE.indexOf('DRIVETRAINS = {')))
    .matchAll(/^    "(\w+)":/gm)].map((m) => m[1]);
  assert.deepEqual(DRIVETRAINS.map((d) => d.key), drivetrains);
  assert.deepEqual(DRIVETRAINS.map((d) => d.label), ['Keep', 'RWD', 'AWD', 'FWD']);
});

test('the page lists exactly the backend\'s checks, in its order, with the same severities and names', () => {
  const block = META.slice(META.indexOf('RULES = {'), META.indexOf('\n}\n', META.indexOf('RULES = {')));
  const backend = [...block.matchAll(/^    "([a-z-]+)": \("(error|warning|note)", "([^"]+)"\)/gm)]
    .map((m) => ({ id: m[1], severity: m[2], title: m[3] }));
  assert.ok(backend.length >= 14);
  assert.deepEqual(CHECKS.map((c) => ({ id: c.id, severity: c.severity, title: c.title })), backend);
  for (const c of CHECKS) assert.ok(c.text.length > 40, c.id);
  // Every rule the checks can report is in the catalog.
  for (const m of META.matchAll(/_finding\(\s*"([a-z-]+)"/g)) assert.ok(backend.some((r) => r.id === m[1]), m[1]);
});

test('what a tune never touches is the backend\'s list', () => {
  const never = /NEVER_EDITED = \(([^)]+)\)/s.exec(META)[1].match(/"(\w+)"/g).map((s) => s.replace(/"/g, ''));
  assert.deepEqual([...NEVER_TUNED], never);
  for (const name of ['handlingName', 'nInitialDriveGears', 'strHandlingFlags', 'AIHandling', 'SubHandlingData']) {
    assert.ok(NEVER_TUNED.includes(name), name);
  }
  assert.ok(TUNED_GROUPS.length >= 8);
});

test('a file is refused in words before it is read', () => {
  assert.equal(fileProblem('handling.meta', 'handling.meta', 2836, MAX_HANDLING_BYTES), null);
  assert.equal(fileProblem('handling.meta', 'handling.meta', MAX_HANDLING_BYTES, MAX_HANDLING_BYTES), null);
  assert.equal(fileProblem('handling.meta', 'handling.meta', MAX_HANDLING_BYTES + 1, MAX_HANDLING_BYTES),
    'This handling.meta is 301 KB; the limit is 300 KB.');
  assert.equal(fileProblem('vehicles.meta', 'vehicles.meta', MAX_VEHICLES_BYTES + 1, MAX_VEHICLES_BYTES),
    'This vehicles.meta is 1,001 KB; the limit is 1,000 KB.');
  assert.equal(fileProblem('handling.meta', 'handling.meta', 0, MAX_HANDLING_BYTES), 'That handling.meta is empty.');
  for (const name of ['car.zip', 'dlc.rpf', 'sultan.ytd', 'fxmanifest.lua', 'shot.PNG']) {
    assert.match(fileProblem('handling.meta', name, 100, MAX_HANDLING_BYTES), /is not a handling\.meta/, name);
  }
  assert.equal(fileProblem('handling.meta', 'handling (2).meta.xml', 100, MAX_HANDLING_BYTES), null);
});

test('a size over a cap never reads as the cap', () => {
  assert.equal(sizeText(300_000), '300 KB');
  assert.equal(sizeText(300_001), '301 KB');
  assert.equal(sizeText(1), '1 KB');
  assert.equal(sizeText(2_533_915), '2,534 KB');
});

test('the summary counts errors and warnings, never notes', () => {
  assert.equal(summaryText({ errors: 0, warnings: 0 }), 'No problems found by these checks.');
  assert.equal(summaryText({ errors: 1, warnings: 0 }), '1 error');
  assert.equal(summaryText({ errors: 2, warnings: 1 }), '2 errors, 1 warning');
  assert.equal(summaryText({ errors: 0, warnings: 3 }), '3 warnings');
  const result = { findings: [{ severity: 'error', rule: 'a' }, { severity: 'note', rule: 'b' }, { severity: 'warning', rule: 'c' }] };
  assert.deepEqual(countedFindings(result).map((f) => f.rule), ['a', 'c']);
  assert.deepEqual(noteFindings(result).map((f) => f.rule), ['b']);
});

test('the one vehicle that can be tuned is picked; with several the owner picks', () => {
  assert.equal(defaultPick([item()]), 'SULTANX');
  assert.equal(defaultPick([item(), item({ name: 'BOAT', tunable: false, class: 'boat' })]), 'SULTANX');
  assert.equal(defaultPick([item(), item({ name: 'OTHER' })]), null);
  assert.equal(defaultPick([item({ tunable: false })]), null);
  assert.equal(defaultPick([]), null);
});

test('every speed the page writes says approx.', () => {
  assert.equal(speedText(186), 'approx. 186 km/h');
  assert.equal(speedText(193.1, 'mph'), 'approx. 120 mph');
  assert.equal(itemLine(item()), 'car · AWD · 6 gears · top speed approx. 186 km/h');
  assert.equal(itemLine(item(), 'mph'), 'car · AWD · 6 gears · top speed approx. 116 mph');
  assert.equal(itemLine(item({ models: ['sultanx', 'sultanx2', 'a', 'b', 'c'] })),
    'car · AWD · 6 gears · top speed approx. 186 km/h · used by sultanx, sultanx2, a and 2 more');
  assert.equal(itemLine(item({ class: 'boat', tunable: false })), 'boat');
  assert.equal(itemLine(item({ gears: 1, drivetrain: null, approx_top_speed_kmh: null })), 'car · 1 gear');
  assert.equal(topSpeedLine(null), null);
  assert.equal(topSpeedLine({ before_kmh: 174, after_kmh: 174, target_kmh: null, unit: 'kmh' }), null);
  assert.equal(topSpeedLine({ before_kmh: 174, after_kmh: 200, target_kmh: 200, unit: 'kmh' }),
    'Top speed setting: approx. 174 km/h before, approx. 200 km/h now (you asked for approx. 200 km/h). This is a '
    + 'rule of thumb from fInitialDriveMaxFlatVel; drag, mass and gearing decide what the car really reaches.');
  assert.match(topSpeedLine({ before_kmh: 174, after_kmh: 174, target_kmh: 322, unit: 'mph' }),
    /^Top speed setting unchanged: approx\. 108 mph \(you asked for approx\. 200 mph\)\./);
  // No speed figure in this file or on the page is written without it.
  for (const [name, source] of [['lib', LIB], ['page', PAGE]]) {
    for (const m of source.matchAll(/(.{0,12})\$\{[^}]*\} ?(km\/h|mph)/g)) {
      assert.match(m[1], /approx\. $/, `${name}: ${m[0]}`);
    }
    // Nor is a figure typed out without it (an example in a comment included).
    for (const m of source.matchAll(/(.{0,8})\b\d+ ?(km\/h|mph)/g)) assert.match(m[1], /approx\. $/, `${name}: ${m[0]}`);
  }
});

test('the copy claims nothing it cannot: no tested, perfect or realistic-physics handling', () => {
  const copy = [JSON.stringify(HANDLING_FAQ), JSON.stringify(CHECKS), JSON.stringify(HONESTY), JSON.stringify(HANDLING_SEO),
    JSON.stringify(PRESETS), installNotes('X', 'handling.meta').join(' '), PAGE].join('\n');
  // "tested" only as "not tested"; "test-drive" is the owner's own verb.
  for (const m of copy.matchAll(/(.{0,10})\btested\b/gi)) assert.match(m[1], /not $/i, m[0]);
  assert.doesNotMatch(copy, /realistic physics/i);
  assert.doesNotMatch(copy, /perfect/i);
  assert.doesNotMatch(copy, /guarantee/i);
  assert.doesNotMatch(copy, /\bexact (top )?speed of\b/i);
  // And it says what the values are.
  assert.equal(HONESTY[0], 'The new values are a starting point, not tested in-game. Drive the car and adjust.');
  assert.match(HONESTY[1], /drag, mass and gearing/);
  assert.match(PAGE, /HONESTY\[0\]/);
  assert.match(PAGE, /HONESTY\[1\]/);
});

test('the form: defaults, the slider words, the top speed field', () => {
  const form = defaultForm();
  assert.deepEqual(form, { preset: 'realistic', drivetrain: 'keep', topSpeed: '', unit: 'kmh', note: '',
    sliders: { acceleration: 'same', grip: 'same', braking: 'same', stiffness: 'same', ride_height: 'same' } });
  assert.equal(sliderWord('braking', 'less'), 'weaker');
  assert.equal(sliderWord('stiffness', 'more'), 'stiffer');
  assert.equal(sliderWord('ride_height', 'less'), 'lower');
  assert.equal(sliderWord('grip', 'same'), 'same');
  assert.equal(topSpeedValue(''), null);
  assert.equal(topSpeedValue(' 200 '), 200);
  assert.equal(topSpeedValue('187,5'), 187.5);
  assert.ok(Number.isNaN(topSpeedValue('fast')));
  assert.equal(topSpeedProblem('', 'kmh'), null);
  assert.equal(topSpeedProblem('200', 'kmh'), null);
  assert.equal(topSpeedProblem('40', 'kmh'), null);
  assert.equal(topSpeedProblem('400', 'kmh'), null);
  assert.equal(topSpeedProblem('248', 'mph'), null);
  assert.equal(topSpeedProblem('25', 'mph'), null);
  for (const [text, unit] of [['39', 'kmh'], ['401', 'kmh'], ['249', 'mph'], ['fast', 'kmh'], ['-5', 'kmh'], ['1e3', 'kmh']]) {
    assert.match(topSpeedProblem(text, unit), /^A top speed target is a number between \d+ and \d+ (km\/h|mph)\./, text);
  }
  assert.equal(topSpeedHint('200', 'kmh'),
    'Aims fInitialDriveMaxFlatVel at about 167. Drag, mass and gearing decide what the car really reaches.');
  assert.equal(topSpeedHint('', 'kmh'), null);
  assert.equal(topSpeedHint('900', 'kmh'), null);
  assert.equal(noteLength('  héllo 😀 '), 7);
  assert.equal(formProblem(form), null);
  assert.equal(formProblem({ ...form, note: 'x'.repeat(500) }), null);
  assert.equal(formProblem({ ...form, note: 'x'.repeat(501) }), 'The note is 501 characters; keep it under 500.');
  assert.equal(formProblem({ ...form, note: 'x'.repeat(120) }, 100), 'The note is 120 characters; keep it under 100.');
  assert.match(formProblem({ ...form, topSpeed: '9' }), /top speed target/);
});

test('the tune request carries the form as the server reads it, and the price the button showed', () => {
  const form = { ...defaultForm(), preset: 'drift', drivetrain: 'rwd', topSpeed: '124', unit: 'mph', note: '  easy to hold  ',
    sliders: { ...defaultForm().sliders, grip: 'less' } };
  assert.deepEqual(tuneBody('QUJD', 'my handling.meta', 'SULTANX', form), {
    handling_b64: 'QUJD', file_name: 'my handling.meta', handling_name: 'SULTANX', preset: 'drift',
    sliders: { acceleration: 'same', grip: 'less', braking: 'same', stiffness: 'same', ride_height: 'same' },
    drivetrain: 'rwd', top_speed: 124, top_speed_unit: 'mph', note: 'easy to hold', expected_credits: 1,
  });
  const plain = tuneBody('QUJD', '', 'X', defaultForm());
  assert.equal(plain.top_speed, null);
  assert.equal(plain.file_name, 'handling.meta');
});

test('the file travels as its bytes, whatever they are', () => {
  const bytes = new Uint8Array(70_000);
  for (let i = 0; i < bytes.length; i += 1) bytes[i] = (i * 31 + 7) % 256;   // every byte value, past one chunk
  const encoded = toBase64(bytes);
  assert.match(encoded, /^[A-Za-z0-9+/]+=*$/);
  assert.deepEqual(fromBase64(encoded), bytes);
  assert.deepEqual(fromBase64(toBase64(new Uint8Array(0))), new Uint8Array(0));
  const bom = new Uint8Array([0xef, 0xbb, 0xbf, 0x3c, 0x0d, 0x0a, 0xe9, 0x00]);
  assert.deepEqual(fromBase64(toBase64(bom)), bom);
  assert.deepEqual([...textBytes('é<')], [0xc3, 0xa9, 0x3c]);
});

const RESULT = {
  kind: 'handling', title: 'SULTANX · Drift', handling_name: 'SULTANX', vehicle_class: 'car', file_name: 'handling.meta',
  request: { preset: 'drift', drivetrain: 'rwd', note: '', top_speed: null, top_speed_unit: 'kmh', sliders: {} },
  changes: [{ field: 'fBrakeForce', label: 'Brake force', old: '0.700000', new: '0.900000', reason: 'Shorter stops.' }],
  adjusted: [{ field: 'fSteeringLock', proposed: '120', applied: '85', why: 'The tuner keeps fSteeringLock between 20 and 85.' }],
  dropped: [{ field: 'strHandlingFlags', why: 'It is not a value the tuner edits.' }],
  notes: ['Try it.'], top_speed: null, file_b64: 'QUJD', bytes: 3, retried: false,
};

test('a result is read defensively and described in words', () => {
  assert.deepEqual(tuneResult(RESULT), RESULT);
  for (const bad of [null, 'x', {}, { ...RESULT, kind: 'fix' }, { ...RESULT, file_b64: 5 }, { ...RESULT, changes: 'none' }]) {
    assert.equal(tuneResult(bad), null);
  }
  const bare = tuneResult({ kind: 'handling', file_b64: 'QQ==', changes: [], file_name: '', notes: ['a', 3] });
  assert.deepEqual([bare.adjusted, bare.dropped, bare.notes, bare.file_name], [[], [], ['a'], 'handling.meta']);
  assert.equal(changesText(RESULT), '1 value changed in SULTANX');
  assert.equal(changesText({ ...RESULT, changes: [1, 2, 3] }), '3 values changed in SULTANX');
  assert.equal(adjustedText(RESULT.adjusted[0]),
    'fSteeringLock: the AI proposed 120, written as 85. The tuner keeps fSteeringLock between 20 and 85.');
  assert.equal(adjustedText({ field: 'fDriveBiasFront', proposed: null, applied: '0', why: 'The drivetrain was set to RWD and the answer left it out.' }),
    'fDriveBiasFront set to 0. The drivetrain was set to RWD and the answer left it out.');
});

test('the install notes say the four things that make a handling.meta take effect', () => {
  const notes = installNotes('SULTANX', 'handling.meta');
  assert.equal(notes.length, 5);
  assert.match(notes[1], /<handlingId> must be SULTANX: the same name as this item's <handlingName>/);
  assert.match(notes[2], /files \{ 'handling\.meta' \} and data_file 'HANDLING_FILE' 'handling\.meta'/);
  assert.match(notes[3], /Restart the resource/);
  assert.match(notes[4], /Test-drive it and adjust\. These values are a starting point/);
  assert.deepEqual(manifestLines("my'handling.meta"), ["files { 'myhandling.meta' }", "data_file 'HANDLING_FILE' 'myhandling.meta'"]);
});

test('the streaming row says what leaving does, before and after the answer is in', () => {
  assert.match(tuneStatus(false).note, /Closing the tab now cancels the tune\. Nothing is charged/);
  assert.match(tuneStatus(true).note, /saved to your account even if this tab closes/);
  assert.notEqual(tuneStatus(false).label, tuneStatus(true).label);
});

test('refusals show the server\'s sentence; without one, ours still says nothing was charged', () => {
  const server = { detail: { error: 'not_tunable', message: 'PACKBOAT cannot be tuned. It is a boat. Nothing was charged.' } };
  assert.equal(tuneErrorMessage(400, server), server.detail.message);
  for (const status of [401, 413, 422, 500]) assert.match(tuneErrorMessage(status, null), /Nothing was charged\.$/, String(status));
  assert.match(tuneErrorMessage(null, null), /look under Recent tunes/);
  assert.equal(checkErrorMessage(413, { detail: { message: 'This handling.meta is 301 KB; the limit is 300 KB.' } }),
    'This handling.meta is 301 KB; the limit is 300 KB.');
  assert.match(checkErrorMessage(null, null), /Could not reach the checker/);
  assert.match(checkErrorMessage(429, null), /Too many checks/);
  assert.match(checkErrorMessage(500, { detail: 'boom' }), /could not run/);
});

test('the route is a public, prerendered page with its own title, description and FAQ data', () => {
  assert.equal(HANDLING_PATH, '/fivem-handling-tuner');
  assert.ok(PUBLIC_PATHS.includes(HANDLING_PATH));
  assert.ok(HANDLING_SEO.title.length <= 60, String(HANDLING_SEO.title.length));
  assert.ok(HANDLING_SEO.description.length >= 120 && HANDLING_SEO.description.length <= 160, String(HANDLING_SEO.description.length));
  const faq = handlingFaqJsonLd();
  assert.equal(faq['@type'], 'FAQPage');
  assert.deepEqual(faq.mainEntity.map((q) => q.name), HANDLING_FAQ.map((f) => f.q));
  assert.ok(HANDLING_FAQ.length >= 6);
  assert.match(read('../src/lib/seo.ts'), /\[HANDLING_PATH\]: \{ \.\.\.HANDLING_SEO, path: HANDLING_PATH \}/);
  // The FAQ data carries the tune's price: the server's once the build saw it on credits v2.
  assert.match(read('../src/prerender.tsx'), /path === HANDLING_PATH \? handlingFaqJsonLd\(buildActionCredits\('handling'\) \?\? undefined\)/);
  assert.match(read('../src/App.tsx'), /<Route path="\/fivem-handling-tuner" element=\{<HandlingTuner \/>\} \/>/);
});

test('the page says what a check and a tune cost, and never names a file in the journey log', () => {
  assert.match(PAGE, /Checking the file is free and needs no account;\s+a tune costs \{tunePriceText\}\./);
  assert.equal(TUNE_PRICE, '1 credit');
  // The page's price is the server's (GET /credits/prices), then the build's
  // read of it, and only then this file's constant — the old price.
  assert.match(PAGE, /const tuneCost = prices\?\.handling \?\? buildActionCredits\('handling'\) \?\? HANDLING_CREDITS;/);
  assert.match(PAGE, /const tunePriceText = tunePrice\(tuneCost\);/);
  assert.match(PAGE, /tuneBody\(toBase64\(source\.bytes\), source\.name, item\.name, form, tuneCost\)/);
  assert.equal(tunePrice(10), '10 credits');
  assert.match(handlingFaq(10).find((f) => f.q === 'What does it cost?').a, /A tune costs 10 credits and is charged only when the tuned file is delivered/);
  assert.deepEqual(handlingFaq(), HANDLING_FAQ);
  assert.match(JSON.stringify(handlingFaqJsonLd(10)), /A tune costs 10 credits/);
  assert.equal(tuneBody('QUJD', '', 'X', defaultForm(), 10).expected_credits, 10);
  assert.equal(tuneBody('QUJD', '', 'X', defaultForm()).expected_credits, 1);
  assert.match(HANDLING_FAQ.find((f) => f.q === 'What does it cost?').a, /A tune costs 1 credit and is charged only when the tuned file is delivered/);
  // The price is written from the constant, never typed out beside it.
  assert.doesNotMatch(PAGE + LIB.replace(/^.*TUNE_PRICE = .*$/m, ''), /\b\d+ credits?\b/);
  assert.match(PAGE, /charged only when the tuned file is delivered/);
  assert.match(PAGE, /A check calls no AI and nothing of it is stored/);
  // Errors render on the page, never as a toast, and the events are fixed labels:
  // no handling name, file name or server sentence reaches the visit journey.
  assert.doesNotMatch(PAGE, /useToast|show\(/);
  for (const m of PAGE.matchAll(/trackEvent\('(action|error)', (`[^`]*`|'[^']*')\)/g)) {
    assert.doesNotMatch(m[2], /item\.name|source\.name|handling_name|message/, m[0]);
  }
  assert.equal([...PAGE.matchAll(/trackEvent\(/g)].length, 4);
});
