import test from 'node:test';
import assert from 'node:assert/strict';
import { MAX_IMAGE_BYTES, MAX_IMAGES, screenshotProblem, sniffImageType } from '../src/lib/images.ts';

// Screenshot → script, before an upload (src/lib/images.ts). The server checks
// the same things again on the bytes (backend image_upload.py).

const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13]);
const JPEG = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 16]);
const WEBP = new Uint8Array([...'RIFF'].map((c) => c.charCodeAt(0)).concat([0, 0, 0, 0], [...'WEBP'].map((c) => c.charCodeAt(0))));
const GIF = new Uint8Array([...'GIF89a'].map((c) => c.charCodeAt(0)));
const GIF87 = new Uint8Array([...'GIF87a'].map((c) => c.charCodeAt(0)));
const BMP = new Uint8Array([0x42, 0x4d, 0, 0, 0, 0]);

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

test('png, jpg, webp and gif up to 5 MB, two per message', () => {
  assert.equal(MAX_IMAGES, 2);
  assert.equal(MAX_IMAGE_BYTES, 5 * 1024 * 1024);
  const shot = (over = {}) => ({ name: 'ui.png', type: 'image/png', size: 200_000, ...over });
  assert.equal(screenshotProblem(shot(), 0, PNG), null);
  assert.equal(screenshotProblem(shot({ name: 'ui.webp', type: 'image/webp' }), 1, new Uint8Array(WEBP)), null);
  assert.match(screenshotProblem(shot(), 2, PNG), /up to 2 screenshots/);
  assert.match(screenshotProblem(shot({ size: MAX_IMAGE_BYTES + 1 }), 0, PNG), /up to 5 MB/);
  assert.equal(screenshotProblem(shot({ name: 'ui.gif', type: 'image/gif' }), 0, GIF), null);
  assert.equal(screenshotProblem(shot({ name: 'ui.png' }), 0, GIF), null);                   // a renamed GIF: by its bytes
  assert.match(screenshotProblem(shot({ name: 'ui.bmp', type: 'image/bmp' }), 0, BMP), /PNG, JPEG, WebP or GIF/);
  assert.match(screenshotProblem(shot({ name: 'ui.png' }), 0, BMP), /PNG, JPEG, WebP or GIF/);   // a renamed BMP
  assert.equal(screenshotProblem(shot({ name: 'shot.jpg', type: '' }), 0), null);            // no bytes yet: by name
  assert.equal(screenshotProblem(shot({ name: 'anim.GIF', type: '' }), 0), null);
  assert.match(screenshotProblem(shot({ size: 0 }), 0, PNG), /empty/);
});
