// Honesty audit of everything the video can show as text: the script lines
// exactly as given, plus the few labels the scenes add, and none of the words
// the brief rules out. Run after any copy change; `npm run check` runs it too.

import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SCRIPT, SHOWREEL_SCRIPT } from '../src/script.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');

// The brief's seven lines, word for word.
const BRIEF = [
  "Your FiveM resource won't start?",
  'Paste it into the free RPForge Script Checker.',
  'It reads your fxmanifest and your Lua, and shows every mistake it finds, with the file and the line.',
  "'gtav' instead of 'gta5'. io calls FiveM doesn't have. A text box with no SetNuiFocus.",
  "QBCore, ESX, Qbox or standalone. No account. Your code isn't stored.",
  'And job scripts from RPForge are now built to check rank on the server, keep a ledger for society money, and lock the job stash.',
  'Free script checker. rpforge.co',
];

// Every other string a scene renders, by file. Anything else is a failure.
const ALLOWED_LABELS = {
  'Hook.tsx': ['[   resources] Starting resource ', 'shop', '[      script] Error loading script client/main.lua', "Couldn't start resource shop."],
  'Mistakes.tsx': ['no SetNuiFocus', 'gta', 'v', '5'],
  'Frameworks.tsx': ['QBCore', 'ESX', 'Qbox', 'Standalone'],
  'Jobs.tsx': ['rank checked on the server', 'society ledger', 'job stash locked', 'server/jobs.lua', 'QBCore'],
  'EndCard.tsx': ['RP Forge', 'rpforge.co/fivem-script-checker', 'Free. No signup.'],
  'Video.tsx': ['Run `npm run shots` and `npm run vo` first.'],
  // The showreel cut.
  'Showreel.tsx': ['Run `npm run shots` and `npm run vo -- --set showreel` first.'],
  'Slam.tsx': [],
  'Drop.tsx': [],
  'Scan.tsx': [],
  'Burst.tsx': [],
  'Stamp.tsx': ['RP Forge', 'rpforge.co/fivem-script-checker', 'Free. No signup.'],
};

// The showreel narration: facts about the tool only.
const SHOWREEL_ALLOWED = [
  "Your FiveM script won't start?",
  'Drop it into the free RPForge Script Checker.',
  'It reads the manifest and the Lua, and points at the line.',
  'QBCore, ESX, Qbox or standalone. No account, nothing stored.',
  'rpforge.co. Free.',
];

// Words the brief rules out anywhere in the video or its code snippet.
const FORBIDDEN = [/\bAI\b/, /100\s?%/, /black friday/i, /testimonial/i, /\busers?\b/i, /tebex/i, /\bpaid\b/i, /vendor/i, /\d[\d,.]*\s*(k|m)?\s*(servers|developers|downloads|customers)/i];

let ok = true;
const fail = (m) => { ok = false; console.log(`FAIL ${m}`); };

SCRIPT.forEach((l, i) => { if (l.text !== BRIEF[i]) fail(`script line ${l.id} differs from the brief: ${l.text}`); });
if (SCRIPT.length !== BRIEF.length) fail('script has a different number of lines than the brief');
SHOWREEL_SCRIPT.forEach((l, i) => { if (l.text !== SHOWREEL_ALLOWED[i]) fail(`showreel line ${l.id} is not the reviewed text: ${l.text}`); });

// JSX text: anything between > and < that is not whitespace or an expression.
const scenes = join(root, 'src', 'scenes');
const showreel = join(root, 'src', 'showreel');
const sceneFiles = [
  ...readdirSync(scenes).map((f) => join(scenes, f)),
  join(root, 'src', 'Video.tsx'),
  ...readdirSync(showreel).map((f) => join(showreel, f)),
];
for (const path of sceneFiles) {
  const src = readFileSync(path, 'utf8');
  const name = path.split('/').pop();
  // `>=`, `=>` and spaced `>`/`<` are operators, not tag ends; a run with a semicolon is code.
  const jsx = src.replace(/>=|=>| > | < /g, '  ');
  const texts = [...jsx.matchAll(/>([^<>{};]*[A-Za-z][^<>{};]*)</g)].map((m) => m[1]).map((t) => t.replace(/\s+/g, ' ').trim()).filter(Boolean);
  for (const t of texts) {
    const allowed = (ALLOWED_LABELS[name] ?? []).some((a) => a.replace(/\s+/g, ' ').trim() === t);
    if (!allowed) fail(`${name} renders text not in the brief or the allowed labels: "${t}"`);
  }
}

// Forbidden words anywhere a viewer could read: scenes, the script, the snippet.
const readable = [
  ...sceneFiles,
  join(root, 'src', 'script.mjs'),
  join(root, 'scripts', 'highlight.mjs'),
];
for (const f of readable) {
  const text = readFileSync(f, 'utf8');
  for (const re of FORBIDDEN) {
    const m = text.match(re);
    if (m) fail(`${f.replace(root + '/', '')} contains "${m[0]}"`);
  }
}

console.log(ok ? 'copy audit passed: the captions are the brief, the labels are listed, no ruled-out words' : 'copy audit failed');
process.exit(ok ? 0 : 1);
