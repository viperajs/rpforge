// Copies verbatim line ranges out of one real ScriptForge resource in
// generated/ into src/code/excerpts.json. The video never contains code that
// is not in that folder: re-run this after changing a range, never hand-edit
// the JSON.
import {readFileSync, writeFileSync} from 'node:fs';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const RESOURCE = 'generated/rpf_bankheist';
const root = join(here, '..', '..', '..', RESOURCE);

// [file, language, first line, last line] — 1-based, inclusive.
const RANGES = [
  ['fxmanifest.lua', 'lua', 1, 15],
  ['config.lua', 'lua', 1, 17],
  ['client.lua', 'lua', 19, 37],
  ['server.lua', 'lua', 40, 67],
  ['README.md', 'markdown', 3, 14],
];

const files = RANGES.map(([name, language, from, to]) => {
  const all = readFileSync(join(root, name), 'utf8').split('\n');
  if (to > all.length) throw new Error(`${name} has only ${all.length} lines`);
  return {name, language, from, lines: all.slice(from - 1, to)};
});

writeFileSync(
  join(here, '..', 'src', 'code', 'excerpts.json'),
  JSON.stringify({resource: RESOURCE, files}, null, 2) + '\n',
);
console.log(files.map((f) => `${f.name}:${f.from}-${f.from + f.lines.length - 1}`).join('  '));
