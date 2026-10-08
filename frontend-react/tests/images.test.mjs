import test from 'node:test';
import assert from 'node:assert/strict';
import { MAX_IMAGE_BYTES, MAX_IMAGES, screenshotProblem, sniffImageType } from '../src/lib/images.ts';

// Screenshot → script, before an upload (src/lib/images.ts). The server checks
// the same things again on the bytes (backend image_upload.py).

const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13]);
const JPEG = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 16]);
const WEBP = new Uint8Array([...'RIFF'].map((c) => c.charCodeAt(0)).concat([0, 0, 0, 0], [...'WEBP'].map((c) => c.charCodeAt(0))));
const GIF = new Uint8Array([...'GIF89a'].map((c) => c.charCodeAt(0)));

test('types are read from the first bytes', () => {
  assert.equal(sniffImageType(PNG), 'image/png');
  assert.equal(sniffImageType(JPEG), 'image/jpeg');
  assert.equal(sniffImageType(new Uint8Array(WEBP)), 'image/webp');
  assert.equal(sniffImageType(GIF), null);
  assert.equal(sniffImageType(new TextEncoder().encode('<svg/>')), null);
});

test('png, jpg and webp up to 5 MB, two per message', () => {
  assert.equal(MAX_IMAGES, 2);
  assert.equal(MAX_IMAGE_BYTES, 5 * 1024 * 1024);
  const shot = (over = {}) => ({ name: 'ui.png', type: 'image/png', size: 200_000, ...over });
  assert.equal(screenshotProblem(shot(), 0, PNG), null);
  assert.equal(screenshotProblem(shot({ name: 'ui.webp', type: 'image/webp' }), 1, new Uint8Array(WEBP)), null);
  assert.match(screenshotProblem(shot(), 2, PNG), /up to 2 screenshots/);
  assert.match(screenshotProblem(shot({ size: MAX_IMAGE_BYTES + 1 }), 0, PNG), /up to 5 MB/);
  assert.match(screenshotProblem(shot({ name: 'ui.gif', type: 'image/gif' }), 0, GIF), /PNG, JPEG or WebP/);
  assert.match(screenshotProblem(shot({ name: 'ui.png' }), 0, GIF), /PNG, JPEG or WebP/);   // a renamed GIF
  assert.equal(screenshotProblem(shot({ name: 'shot.jpg', type: '' }), 0), null);            // no bytes yet: by name
  assert.match(screenshotProblem(shot({ size: 0 }), 0, PNG), /empty/);
});
