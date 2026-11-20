import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import { DEFAULT_WAIT_SECONDS, countsText, minutesLeft, resultStatus, summaryLine, waitSeconds, waitStatus } from '../../src/status';
import { displayHost, isLoopback, noticeNeeded, noticeText } from '../../src/notice';
import { isInside, relativePath } from '../../src/resource';
import * as path from 'node:path';

test('status bar: errors and warnings, or clean', () => {
  assert.equal(resultStatus({ errors: 2, warnings: 3 }), 'RPForge: 2 errors, 3 warnings');
  assert.equal(resultStatus({ errors: 1, warnings: 1 }), 'RPForge: 1 error, 1 warning');
  assert.equal(resultStatus({ errors: 0, warnings: 4 }), 'RPForge: 4 warnings');
  assert.equal(resultStatus({ errors: 5, warnings: 0 }), 'RPForge: 5 errors');
  assert.equal(resultStatus({ errors: 0, warnings: 0 }), 'RPForge: clean');
  // Information findings never make a resource "not clean".
  assert.equal(resultStatus({ errors: 0, warnings: 0, info: 7 }), 'RPForge: clean');
  assert.equal(countsText({ errors: 0, warnings: 0 }), '');
});

test('status bar: rate limited, in whole minutes rounded up', () => {
  assert.equal(waitStatus('rate_limited', 600), 'RPForge: rate limited, retry in 10 min');
  assert.equal(waitStatus('rate_limited', 61), 'RPForge: rate limited, retry in 2 min');
  assert.equal(waitStatus('rate_limited', 5), 'RPForge: rate limited, retry in 1 min');
  assert.equal(waitStatus('busy', 60), 'RPForge: checker busy, retry in 1 min');
  assert.equal(waitStatus('rate_limited', null), 'RPForge: rate limited');
  assert.equal(minutesLeft(0), 1);
});

test('a wait with no Retry-After is a minute, never no wait at all', () => {
  // Without one, a 429 used to set no wait: with check-on-save on, every
  // save sent the resource again.
  assert.equal(DEFAULT_WAIT_SECONDS, 60);
  assert.equal(waitSeconds(null), 60);
  assert.equal(waitSeconds(600), 600);
  assert.equal(waitSeconds(1), 1);
  assert.equal(waitSeconds(0), 0);
  assert.equal(waitStatus('rate_limited', waitSeconds(null)), 'RPForge: rate limited, retry in 1 min');
});

test('output summary counts information findings too', () => {
  assert.equal(summaryLine({ errors: 1, warnings: 0, info: 2 }), '1 error, 0 warnings, 2 info');
});

test('the notice names rpforge.co for RPForge hosts and the host otherwise', () => {
  assert.equal(displayHost('https://www.rpforge.co'), 'rpforge.co');
  assert.equal(displayHost('https://rpforge.onrender.com/'), 'rpforge.co');
  assert.equal(displayHost('https://checker.example.test:8443'), 'checker.example.test:8443');
  assert.equal(noticeText('https://www.rpforge.co'),
    'Code files of this resource are sent to rpforge.co for a static check. Nothing is executed or stored.');
});

test('the notice is shown once per server name and never for this machine', () => {
  assert.equal(noticeNeeded('https://rpforge.onrender.com', []), true);
  assert.equal(noticeNeeded('https://rpforge.onrender.com', ['rpforge.co']), false);
  assert.equal(noticeNeeded('https://www.rpforge.co', ['rpforge.co']), false);
  assert.equal(noticeNeeded('https://other.example.test', ['rpforge.co']), true);
  for (const local of ['http://localhost:8000', 'http://127.0.0.1:9', 'http://[::1]:8000', 'http://app.localhost']) {
    assert.equal(isLoopback(local), true, local);
    assert.equal(noticeNeeded(local, []), false, local);
  }
  assert.equal(isLoopback('http://127.example.test'), false);
  assert.equal(isLoopback('not a url'), false);
});

test('paths are sent relative to the resource folder with forward slashes', () => {
  const root = path.join(path.sep, 'srv', 'resources', 'shop');
  assert.equal(relativePath(root, path.join(root, 'client', 'main.lua')), 'client/main.lua');
  assert.equal(relativePath(root, path.join(root, '..', 'other', 'x.lua')), 'x.lua');
  assert.equal(relativePath(undefined, path.join(root, 'x.lua')), 'x.lua');
  assert.equal(isInside(root, path.join(root, 'a', 'b.lua')), true);
  assert.equal(isInside(root, root), true);
  assert.equal(isInside(root, path.join(root, '..', 'shop2', 'a.lua')), false);
  // A folder whose name starts with two dots is still inside.
  assert.equal(isInside(root, path.join(root, '..notes', 'a.lua')), true);
  assert.equal(relativePath(root, path.join(root, '..notes', 'a.lua')), '..notes/a.lua');
});
