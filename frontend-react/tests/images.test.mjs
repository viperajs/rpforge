import test from 'node:test';
import assert from 'node:assert/strict';
import {
  MAX_IMAGE_BYTES, MAX_IMAGES, MAX_LONG_SIDE, MAX_SOURCE_BYTES, TOO_MANY_SCREENSHOTS, describeShot, fitLongSide,
  formatBytes, pastedFiles, screenshotProblem, screenshotSlots, screenshotsToAttach, shotCaption, shrinkPlan,
  shrunkProblem, sniffImageType, withoutScreenshotNames,
} from '../src/lib/images.ts';

// Screenshot → script, before an upload (src/lib/images.ts). The server checks
// the same things again on the bytes (backend image_upload.py).

const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13]);
const JPEG = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 16]);
const WEBP = new Uint8Array([...'RIFF'].map((c) => c.charCodeAt(0)).concat([0, 0, 0, 0], [...'WEBP'].map((c) => c.charCodeAt(0))));
const GIF = new Uint8Array([...'GIF89a'].map((c) => c.charCodeAt(0)));
const GIF87 = new Uint8Array([...'GIF87a'].map((c) => c.charCodeAt(0)));
const BMP = new Uint8Array([0x42, 0x4d, 0, 0, 0, 0]);
const MB = 1024 * 1024;

test('types are read from the first bytes', () => {
  assert.equal(sniffImageType(PNG), 'image/png');
  assert.equal(sniffImageType(JPEG), 'image/jpeg');
  assert.equal(sniffImageType(new Uint8Array(WEBP)), 'image/webp');
  assert.equal(sniffImageType(GIF), 'image/gif');            // the server keeps its first frame, as a PNG
  assert.equal(sniffImageType(GIF87), 'image/gif');
  assert.equal(sniffImageType(new TextEncoder().encode('GIF8')), null);
  assert.equal(sniffImageType(BMP), null);
  assert.equal(sniffImageType(new TextEncoder().encode('<svg/>')), null);
});

// Until 2026-10-09 a file over 5 MB was refused outright and the count was
// checked here; now the browser shrinks a picture before uploading it (so the
// source may be up to 20 MB) and the count is screenshotSlots'.
test('png, jpg, webp and gif up to 20 MB before shrinking, 5 MB after', () => {
  assert.equal(MAX_IMAGE_BYTES, 5 * MB);
  assert.equal(MAX_SOURCE_BYTES, 20 * MB);
  const shot = (over = {}) => ({ name: 'ui.png', type: 'image/png', size: 200_000, ...over });
  assert.equal(screenshotProblem(shot(), PNG), null);
  assert.equal(screenshotProblem(shot({ name: 'ui.webp', type: 'image/webp' }), new Uint8Array(WEBP)), null);
  assert.equal(screenshotProblem(shot({ size: 7.1 * MB }), PNG), null);                    // shrunk before it goes
  assert.equal(screenshotProblem(shot({ size: MAX_SOURCE_BYTES }), PNG), null);
  assert.match(screenshotProblem(shot({ size: MAX_SOURCE_BYTES + 1 }), PNG), /20\.0 MB — a screenshot can be up to 20 MB/);
  assert.equal(screenshotProblem(shot({ name: 'ui.gif', type: 'image/gif' }), GIF), null);
  assert.equal(screenshotProblem(shot({ name: 'ui.png' }), GIF), null);                   // a renamed GIF: by its bytes
  assert.match(screenshotProblem(shot({ name: 'ui.bmp', type: 'image/bmp' }), BMP), /PNG, JPEG, WebP or GIF/);
  assert.match(screenshotProblem(shot({ name: 'ui.png' }), BMP), /PNG, JPEG, WebP or GIF/);   // a renamed BMP
  assert.equal(screenshotProblem(shot({ name: 'shot.jpg', type: '' })), null);            // no bytes yet: by name
  assert.equal(screenshotProblem(shot({ name: 'anim.GIF', type: '' })), null);
  assert.match(screenshotProblem(shot({ size: 0 }), PNG), /empty/);
  // What is uploaded after shrinking: the server's limit.
  assert.equal(shrunkProblem(MAX_IMAGE_BYTES), null);
  assert.match(shrunkProblem(MAX_IMAGE_BYTES + 1), /still 5\.0 MB after shrinking it/);
});

test('two per message, however fast they come: the slots left, never below zero', () => {
  assert.equal(MAX_IMAGES, 2);
  assert.equal(screenshotSlots(0, 1), 1);
  assert.equal(screenshotSlots(0, 3), 2);     // three pasted at once: two are taken
  assert.equal(screenshotSlots(1, 2), 1);
  assert.equal(screenshotSlots(2, 1), 0);
  assert.equal(screenshotSlots(3, 1), 0);
  assert.equal(screenshotSlots(0, 0), 0);
});

// A drop of notes.txt, menu.png and cart.png on an empty composer gave the
// first two files the two slots before any type check: notes.txt was refused
// by its type, cart.png by "up to 2", and only menu.png was attached.
test('a file that is no screenshot takes no slot', () => {
  const f = (name, type, size = 200_000) => ({ name, type, size });
  const txt = f('notes.txt', 'text/plain');
  const menu = f('menu.png', 'image/png');
  const cart = f('cart.png', 'image/png');
  const TYPE = 'Screenshots can be PNG, JPEG, WebP or GIF images.';
  assert.deepEqual(screenshotsToAttach([txt, menu, cart], 0), { take: [menu, cart], problems: [TYPE] });
  assert.deepEqual(screenshotsToAttach([menu, cart, f('x.png', 'image/png')], 0),
    { take: [menu, cart], problems: [TOO_MANY_SCREENSHOTS] });
  assert.deepEqual(screenshotsToAttach([txt, menu, cart], 1), { take: [menu], problems: [TYPE, TOO_MANY_SCREENSHOTS] });
  // Too big or empty is known before reading: no slot either.
  const huge = f('huge.png', 'image/png', MAX_SOURCE_BYTES + 1);
  const r = screenshotsToAttach([huge, menu, cart], 0);
  assert.deepEqual(r.take, [menu, cart]);
  assert.match(r.problems[0], /a screenshot can be up to 20 MB/);
  // One message per refusal, however many files share it.
  assert.deepEqual(screenshotsToAttach([txt, f('b.pdf', 'application/pdf')], 0), { take: [], problems: [TYPE] });
  // A file that says nothing about its type (no extension, no type) is left to its bytes.
  const bare = f('screenshot', '');
  assert.deepEqual(screenshotsToAttach([bare, menu], 0), { take: [bare, menu], problems: [] });
  assert.deepEqual(screenshotsToAttach([menu], 2), { take: [], problems: [TOO_MANY_SCREENSHOTS] });
});

// A paste kept only image/* files, so a file copied in Finder or Explorer and
// pasted (notes.txt, doc.pdf, res.zip) was dropped without a word — and its
// name typed into the message — where a drop or the picker said why.
test('a paste hands over every file, like a drop', () => {
  const TYPE = 'Screenshots can be PNG, JPEG, WebP or GIF images.';
  const txt = new File(['hello'], 'notes.txt', { type: 'text/plain' });
  const pdf = new File(['%PDF'], 'doc.pdf', { type: 'application/pdf' });
  const menu = new File([PNG], 'menu.png', { type: 'image/png' });
  const names = (files) => files.map((f) => [f.name, f.type]);
  assert.deepEqual(screenshotsToAttach(pastedFiles([txt]), 0).problems, [TYPE]);
  assert.deepEqual(screenshotsToAttach(pastedFiles([txt, pdf]), 0).problems, [TYPE]);
  const mixed = screenshotsToAttach(pastedFiles([txt, menu]), 0);
  assert.deepEqual([names(mixed.take), mixed.problems], [[['menu.png', 'image/png']], [TYPE]]);
  // A picture pasted from the clipboard can come without a name.
  const bitmap = new File([PNG], '', { type: 'image/png' });
  assert.deepEqual(names(pastedFiles([bitmap])), [['pasted-1.png', 'image/png']]);
  // A file without one that says nothing about its type is left to its bytes;
  // one that does keeps its type, never a .png name it would pass by.
  assert.deepEqual(names(pastedFiles([new File(['x'], '', { type: '' })])), [['', '']]);
  assert.deepEqual(screenshotsToAttach(pastedFiles([new File(['x'], '', { type: 'text/plain' })]), 0).problems, [TYPE]);
  assert.deepEqual(pastedFiles([]), []);
});

test('the long side comes down to 1568 px, like the server does (image_upload._fit)', () => {
  assert.equal(MAX_LONG_SIDE, 1568);
  assert.deepEqual(fitLongSide(4000, 3000), { width: 1568, height: 1176 });
  assert.deepEqual(fitLongSide(3000, 4000), { width: 1176, height: 1568 });
  assert.deepEqual(fitLongSide(2560, 1440), { width: 1568, height: 882 });
  assert.deepEqual(fitLongSide(1920, 1080), { width: 1568, height: 882 });
  assert.deepEqual(fitLongSide(1568, 900), { width: 1568, height: 900 });
  assert.deepEqual(fitLongSide(800, 500), { width: 800, height: 500 });     // never scaled up
  assert.deepEqual(fitLongSide(10000, 3), { width: 1568, height: 1 });      // never 0
});

test('what is re-encoded, and as what', () => {
  const plan = (type, width, height, size) => shrinkPlan({ type, width, height, size });
  // Already fits: sent as it is (the server still strips and re-encodes it).
  assert.equal(plan('image/png', 1280, 720, 300_000), null);
  assert.equal(plan('image/jpeg', 1568, 1176, MAX_IMAGE_BYTES), null);
  // A 4000×3000 PNG over 5 MB: shrunk, kept a PNG when that fits, else WebP
  // (JPEG when the browser can't write WebP), lower quality only after that.
  const big = plan('image/png', 4000, 3000, 7.1 * MB);
  assert.deepEqual([big.width, big.height], [1568, 1176]);
  assert.deepEqual(big.encodings, [
    { type: 'image/png' },
    { type: 'image/webp', quality: 0.9 }, { type: 'image/jpeg', quality: 0.9 },
    { type: 'image/webp', quality: 0.75 }, { type: 'image/jpeg', quality: 0.75 },
  ]);
  // Small enough in pixels but not in bytes: re-encoded at the same size.
  const heavy = plan('image/png', 1500, 1500, 6 * MB);
  assert.deepEqual([heavy.width, heavy.height, heavy.encodings[0].type], [1500, 1500, 'image/png']);
  // A photo: no PNG step.
  const photo = plan('image/jpeg', 4032, 3024, 3 * MB);
  assert.deepEqual([photo.width, photo.height], [1568, 1176]);
  assert.deepEqual(photo.encodings[0], { type: 'image/webp', quality: 0.9 });
  assert.ok(!photo.encodings.some((e) => e.type === 'image/png'));
  assert.equal(plan('image/webp', 2000, 1000, 1 * MB).encodings[0].type, 'image/webp');
  // A GIF always: its first frame, as a PNG.
  const gif = plan('image/gif', 640, 400, 3_000);
  assert.deepEqual([gif.width, gif.height, gif.encodings[0].type], [640, 400, 'image/png']);
});

test('the size the user is shown', () => {
  assert.equal(formatBytes(512), '1 KB');
  assert.equal(formatBytes(842_000), '822 KB');
  assert.equal(formatBytes(7_459_013), '7.1 MB');
  assert.equal(describeShot({ width: 800, height: 500, bytes: 2_365 }), '800×500 · 2 KB');
  assert.equal(describeShot({ width: 1568, height: 1176, bytes: 1_300_000 }, { width: 4000, height: 3000, bytes: 7_459_013 }),
    '1568×1176 · 1.2 MB — shrunk from 4000×3000, 7.1 MB');
  assert.equal(describeShot({ width: 1500, height: 1500, bytes: 900_000 }, { width: 1500, height: 1500, bytes: 6 * MB }),
    '1500×1500 · 879 KB — compressed from 6.0 MB');
  // A GIF's first frame as a PNG can weigh more than the GIF: never "shrunk" then.
  assert.equal(describeShot({ width: 640, height: 400, bytes: 7_475 }, { width: 640, height: 400, bytes: 3_055 }, true),
    "640×400 · 7 KB — the GIF's first frame");
  assert.equal(describeShot({ width: 1568, height: 1045, bytes: 400_000 }, { width: 3000, height: 2000, bytes: 2 * MB }, true),
    "1568×1045 · 391 KB — the GIF's first frame, shrunk from 3000×2000, 2.0 MB");
});

test("the thumbnail's own caption: what is uploaded, and what it weighed before", () => {
  // describeShot's sentence is a hover title, which a phone never shows.
  assert.deepEqual(shotCaption({ width: 800, height: 500, bytes: 2_365 }), ['2 KB']);
  assert.deepEqual(shotCaption({ width: 800, height: 500, bytes: 2_365 }, { width: 800, height: 500, bytes: 2_365 }), ['2 KB']);
  assert.deepEqual(shotCaption({ width: 1568, height: 882, bytes: 2_200_000 }, { width: 3840, height: 2160, bytes: 11_400_000 }),
    ['2.1 MB', 'from 10.9 MB']);
  assert.deepEqual(shotCaption({ width: 1500, height: 1500, bytes: 1_890_000 }, { width: 1500, height: 1500, bytes: 6_700_000 }),
    ['1.8 MB', 'from 6.4 MB']);
  // The GIF's first frame: "from" only when it was shrunk, as in describeShot.
  assert.deepEqual(shotCaption({ width: 640, height: 400, bytes: 7_475 }, { width: 640, height: 400, bytes: 3_055 }, true), ['7 KB']);
  assert.deepEqual(shotCaption({ width: 640, height: 400, bytes: 2_000 }, { width: 640, height: 400, bytes: 3_055 }, true), ['2 KB']);
  assert.deepEqual(shotCaption({ width: 1568, height: 1045, bytes: 400_000 }, { width: 3000, height: 2000, bytes: 2 * MB }, true),
    ['391 KB', 'from 2.0 MB']);
  // Each line fits the 96 px thumbnail (about 15 characters at its size).
  assert.ok(shotCaption({ width: 1568, height: 882, bytes: MB - 1 }, { width: 6000, height: 4000, bytes: MAX_SOURCE_BYTES - 1 })
    .every((line) => line.length <= 15));
});

test("the build's SCREENSHOT NAMES line never shows in the live tail", () => {
  const files = '=== fxmanifest.lua ===\nfx_version "cerulean"\n';
  assert.equal(withoutScreenshotNames(`SCREENSHOT NAMES: Acme Market; ShopCo\n${files}`), files);
  assert.equal(withoutScreenshotNames(`**SCREENSHOT NAMES:** Acme\n\n${files}`), `\n${files}`);
  assert.equal(withoutScreenshotNames('screenshot names: none\n'), '');
  // Still arriving: the start of the line is hidden too.
  assert.equal(withoutScreenshotNames('SCREENSHOT '), '');
  assert.equal(withoutScreenshotNames('SCREENSHOT NAMES'), '');
  assert.equal(withoutScreenshotNames('SCREENSHOT NAMES: Acme Mar'), '');
  // Code is left alone.
  assert.equal(withoutScreenshotNames(files), files);
  assert.equal(withoutScreenshotNames('local Shop = {}\nlocal S'), 'local Shop = {}\nlocal S');
  assert.equal(withoutScreenshotNames('print("SCREENSHOT NAMES: x")\n'), 'print("SCREENSHOT NAMES: x")\n');
});

test('the screenshot cap from /limits is the one the page shrinks to', () => {
  // The env can lower CAP_SCREENSHOT_BYTES under 5 MB: a 3 MB screenshot that
  // fits the default had gone up as it was and been refused by the server.
  const lowered = 2 * MB;
  assert.equal(shrunkProblem(3 * MB), null);
  assert.match(shrunkProblem(3 * MB, lowered), /can be up to 2 MB/);
  assert.match(shrunkProblem(3 * MB, 3_000_000), /can be up to 2\.8 MB/);   // never rounded up to more than it is
  const shot = { type: 'image/jpeg', width: 1568, height: 1176, size: 3 * MB };
  assert.equal(shrinkPlan(shot), null);                       // fits 5 MB: sent as it is
  assert.notEqual(shrinkPlan(shot, lowered), null);           // re-encoded to fit 2 MB
});
