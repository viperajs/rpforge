// What happens when: every on-screen event of every chapter, placed on the
// voice-over's words, and the sound cues those events make. The scenes draw
// from beats(); scripts/export-timeline.mts hands cues() to scripts/audio.py,
// so picture and sound are timed by this one file.
import { at, chapter, until, type Timeline } from './timeline.ts';

export type Beats = ReturnType<typeof beats>;

export function beats(tl: Timeline) {
  const A = (c: string, k: string, n = 0) => at(tl, c, k, n);
  const U = (c: string, k: string, n = 0) => until(tl, c, k, n);
  const ch = (id: string) => chapter(tl, id);

  const problem = {
    card: ch('problem').from + 4,
    zero: A('problem', 'server'),
    needs: [A('problem', 'script'), A('problem', 'job'), A('problem', 'heist'), A('problem', 'shop')],
    editor: A('problem', 'and') - 2,
    cant: A('problem', 'cant'),
    bought: A('problem', 'bought'),
    drop: A('problem', 'bought') + 9,
    spam: A('problem', 'throws'),
    errors: A('problem', 'errors'),
    esx: A('problem', 'esx') - 2,
    qbcore: A('problem', 'qbcore') - 2,
    clash: A('problem', 'qbcore') + 6,
    end: ch('problem').from + ch('problem').duration,
  };

  const reveal = {
    raise: ch('reveal').from + 6,
    hit: A('reveal', 'this') - 2,
    form: A('reveal', 'rp'),
    word: A('reveal', 'forge') - 2,
    end: ch('reveal').from + ch('reveal').duration,
  };

  const coffeeFiles = [
    { key: 'manifest', name: 'fxmanifest.lua' },
    { key: 'config', name: 'config.lua' },
    { key: 'client', name: 'client.lua' },
    { key: 'server', name: 'server.lua' },
    { key: 'database', name: 'sql/install.sql' },
    { key: 'ui', name: 'html/index.html' },
    { key: 'ui', name: 'html/style.css', after: 5 },
    { key: 'ui', name: 'html/script.js', after: 10 },
  ];
  const build = {
    composer: ch('build').from + 3,
    typeStart: A('build', 'describe') + 2,
    typeEnd: U('build', 'words') + 4,
    planOn: A('build', 'plan') + 3,
    send: A('build', 'first') + 2,
    planCard: A('build', 'plan', 1) - 2,
    free: A('build', 'free'),
    generate: A('build', 'then') + 1,
    stream: A('build', 'then') + 6,
    files: coffeeFiles.map((f) => ({ name: f.name, at: A('build', f.key) + (f.after ?? 0) })),
    written: U('build', 'ui') + 6,
    chips: A('build', 'for') - 4,
    fw: [A('build', 'qbcore'), A('build', 'esx'), A('build', 'qbox'), A('build', 'standalone')],
    end: ch('build').from + ch('build').duration,
  };

  const screenshot = {
    image: A('screenshot', 'screenshot') - 4,
    like: A('screenshot', 'like'),
    hover: A('screenshot', 'drop') - 8,
    drop: A('screenshot', 'drop') + 2,
    send: A('screenshot', 'and') + 1,
    builds: A('screenshot', 'builds'),
    result: A('screenshot', 'like', 1) - 4,
    end: ch('screenshot').from + ch('screenshot').duration,
  };

  const fix = {
    broken: A('fix', 'broken'),
    upload: A('fix', 'upload') + 2,
    paste: A('fix', 'paste') + 2,
    send: A('fix', 'fix') - 1,
    card: A('fix', 'back') - 2,
    diff: A('fix', 'diff'),
    wrong: A('fix', 'wrong') - 3,
    changed: A('fix', 'changed') - 3,
    green: U('fix', 'changed') - 2,
    end: ch('fix').from + ch('fix').duration,
  };

  const convert = {
    code: ch('convert').from + 2,
    framework: A('convert', 'framework'),
    hit: A('convert', 'convert') + 1,
    morph: A('convert', 'convert') + 4,
    done: U('convert', 'it', 1) + 2,
    end: ch('convert').from + ch('convert').duration,
  };

  const trust = {
    stages: [0, 1, 2, 3, 4].map((i) => A('trust', 'checked') - 10 + i * 7),
    download: A('trust', 'download') + 2,
    failed: A('trust', 'fails') - 4,
    pay: A('trust', 'pay'),
    account: A('trust', 'pack') - 4,
    never: A('trust', 'never'),
    end: ch('trust').from + ch('trust').duration,
  };

  const checker = {
    zip: A('checker', 'script'),
    hit: A('checker', 'run') + 1,
    page: A('checker', 'run') + 3,
    free: A('checker', 'free'),
    result: A('checker', 'free') + 4,
    findings: [0, 1, 2].map((i) => A('checker', 'free') + 12 + i * 12),
    end: ch('checker').from + ch('checker').duration,
  };

  const end = {
    // The slam waits for the checker's shot to leave (Stage OVERLAP 7: its exit
    // fades late), so the mark never lands on that page's heading.
    logo: ch('end').from + 5,
    url: A('end', 'rpforgeco'),
    frameworks: A('end', 'rpforgeco') + 22,
    start: A('end', 'start'),
    credit: A('end', 'one'),
    hit: U('end', 'credit') + 8,
    end: ch('end').from + ch('end').duration,
  };

  /** Frames on which the mascot's hammer lands. */
  const hits = {
    reveal: [reveal.hit],
    build: [build.send, build.generate],
    fix: [fix.send],
    convert: [convert.hit],
    checker: [checker.hit],
    end: [end.hit],
  };

  return { problem, reveal, build, screenshot, fix, convert, trust, checker, end, hits };
}

/** A sound the mix places: `kind` names a synth in scripts/audio.py. */
export interface Cue { frame: number; kind: string; gain?: number; dur?: number }

/** Every sound effect, on the frames the picture uses. */
export function cues(tl: Timeline): Cue[] {
  const B = beats(tl);
  const out: Cue[] = [];
  const add = (frame: number, kind: string, gain = 1, dur?: number) => out.push({ frame: Math.round(frame), kind, gain, ...(dur ? { dur } : {}) });

  // Camera moves between chapters.
  tl.chapters.forEach((c, i) => {
    if (i === 0) return;
    add(c.from - 7, c.id === 'reveal' ? 'suck' : c.id === 'end' ? 'whoosh_low' : 'whoosh', 0.9);
    if (['build', 'screenshot', 'fix', 'convert', 'trust', 'checker'].includes(c.id)) add(c.from + 1, 'title', 0.7);
  });

  const p = B.problem;
  add(p.card, 'pop', 0.8);
  add(p.zero, 'blip_down', 0.8);
  p.needs.forEach((f, i) => add(f, 'pop', 0.7 + i * 0.05));
  add(p.editor, 'swoosh', 0.6);
  add(p.cant, 'blip_down', 0.7);
  add(p.drop, 'thud', 0.9);
  for (let f = p.spam; f < p.errors + 22; f += 3) add(f, 'error_tick', 0.45);
  add(p.errors, 'impact', 1);
  add(p.esx, 'swoosh', 0.7);
  add(p.qbcore, 'swoosh', 0.7);
  add(p.clash, 'clash', 1);

  const r = B.reveal;
  add(r.raise, 'riser', 0.9, (r.hit - r.raise) / tl.fps);
  add(r.hit, 'anvil', 1.2);
  add(r.hit + 4, 'sparkle', 0.8, 0.9);
  add(r.word, 'boom', 1.1);

  const b = B.build;
  add(b.composer, 'swoosh', 0.5);
  for (let f = b.typeStart; f < b.typeEnd; f += 2) add(f, 'key', 0.32);
  add(b.planOn, 'click', 0.8);
  add(b.send, 'anvil', 0.75);
  add(b.send + 3, 'pop', 0.6);
  add(b.planCard, 'pop', 0.8);
  add(b.free, 'chime', 0.7);
  add(b.generate, 'anvil', 0.8);
  add(b.stream, 'swoosh', 0.5);
  b.files.forEach((f, i) => add(f.at, 'file', 0.75 + (i % 3) * 0.05));
  add(b.chips, 'swoosh', 0.6);
  b.fw.forEach((f) => add(f, 'click', 0.85));

  const s = B.screenshot;
  add(s.image, 'swoosh', 0.8);
  add(s.hover, 'swoosh', 0.4);
  add(s.drop, 'thud', 0.8);
  add(s.send, 'click', 0.7);
  add(s.builds, 'sparkle', 0.7, 0.7);
  add(s.result, 'pop', 0.9);

  const x = B.fix;
  add(x.broken, 'crack', 0.9);
  add(x.upload, 'pop', 0.8);
  add(x.paste, 'paste', 0.8);
  add(x.send, 'anvil', 0.8);
  add(x.card, 'pop', 0.8);
  add(x.diff, 'file', 0.7);
  add(x.wrong, 'tick', 0.6);
  add(x.changed, 'tick', 0.6);
  add(x.green, 'chime', 0.9);

  const c = B.convert;
  add(c.framework, 'blip_down', 0.5);
  add(c.hit, 'anvil', 0.9);
  add(c.morph, 'morph', 0.8, 0.8);
  add(c.done, 'chime', 0.7);

  const t = B.trust;
  t.stages.forEach((f) => add(f + 6, 'tick', 0.7));
  add(t.download, 'click', 0.8);
  add(t.failed, 'error_tick', 0.6);
  add(t.pay, 'coin', 0.8);
  add(t.account, 'pop', 0.6);
  add(t.never, 'chime', 0.8);

  const k = B.checker;
  add(k.zip, 'swoosh', 0.7);
  add(k.hit, 'anvil', 0.8);
  add(k.page, 'swoosh', 0.5);
  add(k.free, 'chime', 0.5);
  add(k.result, 'pop', 0.7);
  k.findings.forEach((f) => add(f, 'error_tick', 0.6));

  const e = B.end;
  add(e.logo, 'boom', 1);
  add(e.url, 'pop', 0.8);
  add(e.frameworks, 'pop', 0.6);
  add(e.start, 'swoosh', 0.5);
  add(e.credit, 'chime', 0.9);
  add(e.hit, 'anvil', 1);

  return out.sort((a, b2) => a.frame - b2.frame);
}
