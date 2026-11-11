/** The home page's replay of one real build (lib/demos/coffeeShop.ts): what is
 * on screen at each moment of the loop, as a function of time alone. The
 * component (components/home/BuildReplay.tsx) only runs the clock and draws
 * the frame, so the prerendered page, a paused replay and reduced motion all
 * show a frame this file computes, and tests/homeReplay.test.mjs can walk the
 * whole loop without a browser.
 *
 * The order is the one the product has: the description is typed and sent, the
 * files are written one after another, the first draft is checked and — in a
 * build that needed it — sent back once with its finding, then every stage
 * runs on the corrected draft and the result is delivered.
 * Pure: type imports only, so node can load it as it is. */
import type { DemoStageStatus, HomeDemo } from './demos/coffeeShop';

export const REPLAY_TIMING = {
  idleMs: 500,
  typeCharsPerSecond: 58,
  sendPauseMs: 450,
  msPerLine: 26,
  fileMinMs: 420,
  fileMaxMs: 1500,
  /** The stage that finds the first draft's problem is "running" this long. */
  firstCheckMs: 800,
  /** The finding stays on screen this long: it is the part worth reading. */
  caughtMs: 4600,
  sentBackMs: 700,
  stageMs: 520,
  settleMs: 500,
  /** The delivered result rests before the loop starts over. */
  holdMs: 9000,
} as const;

/** The stage whose check found the first draft's problem: static validation. */
export const FLAGGING_STAGE = 0;

export type StageView = 'waiting' | 'running' | 'flagged' | DemoStageStatus;
export type ReplayPhase = 'typing' | 'writing' | 'checking' | 'done';

export interface ReplayPlan {
  typeStart: number;
  typeEnd: number;
  sentAt: number;
  files: { start: number; end: number; lines: number }[];
  checkStart: number;
  /** While the first draft's finding is on screen; null for a build that needed no correction. */
  caught: { start: number; end: number } | null;
  stages: { start: number; end: number }[];
  doneAt: number;
  /** One whole loop, the rest on the result included. */
  total: number;
}

export interface ReplayFrame {
  phase: ReplayPhase;
  /** 0 describe · 1 write · 2 check · 3 deliver. */
  step: number;
  /** Characters of the description typed into the composer (0 once it is sent). */
  typed: number;
  sent: boolean;
  /** Files in the checklist so far, and how many of them are finished. */
  filesListed: number;
  filesDone: number;
  /** The file being written and how many of its lines are out. */
  writing: { index: number; lines: number } | null;
  stages: StageView[];
  caught: boolean;
  retried: boolean;
  /** 0..1 from the first keystroke to the delivered result. */
  progress: number;
}

const lineCount = (content: string) => content.split('\n').length;
const clamp = (n: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, n));

export function planReplay(demo: HomeDemo, timing: typeof REPLAY_TIMING = REPLAY_TIMING): ReplayPlan {
  const typeStart = timing.idleMs;
  const typeEnd = typeStart + Math.round((demo.description.length / timing.typeCharsPerSecond) * 1000);
  const sentAt = typeEnd + timing.sendPauseMs;

  let at = sentAt + timing.sendPauseMs;
  const files = demo.files.map((f) => {
    const lines = lineCount(f.content);
    const start = at;
    at += clamp(lines * timing.msPerLine, timing.fileMinMs, timing.fileMaxMs);
    return { start, end: at, lines };
  });

  const checkStart = at + timing.settleMs;
  at = checkStart;
  let caught: ReplayPlan['caught'] = null;
  if (demo.checks.retried) {
    const start = at + timing.firstCheckMs;
    caught = { start, end: start + timing.caughtMs };
    at = caught.end + timing.sentBackMs;
  }
  const stages = demo.checks.stages.map(() => {
    const start = at;
    at += timing.stageMs;
    return { start, end: at };
  });
  const doneAt = at + timing.settleMs;
  return { typeStart, typeEnd, sentAt, files, checkStart, caught, stages, doneAt, total: doneAt + timing.holdMs };
}

export function frameAt(demo: HomeDemo, plan: ReplayPlan, time: number): ReplayFrame {
  const t = clamp(time, 0, plan.total);
  const sent = t >= plan.sentAt;
  const typed = sent ? 0
    : Math.round(clamp((t - plan.typeStart) / Math.max(1, plan.typeEnd - plan.typeStart), 0, 1) * demo.description.length);

  const filesListed = plan.files.filter((f) => t >= f.start).length;
  const filesDone = plan.files.filter((f) => t >= f.end).length;
  const current = plan.files.findIndex((f) => t >= f.start && t < f.end);
  const writing = current < 0 ? null : {
    index: current,
    lines: Math.max(1, Math.ceil(((t - plan.files[current].start) / (plan.files[current].end - plan.files[current].start))
      * plan.files[current].lines)),
  };

  const done = t >= plan.doneAt;
  const checking = !done && t >= plan.checkStart;
  const caught = !!plan.caught && t >= plan.caught.start && t < plan.caught.end;
  const retried = !!plan.caught && t >= plan.caught.end;
  const secondPass = plan.stages.length > 0 && t >= plan.stages[0].start;

  const stages: StageView[] = demo.checks.stages.map((stage, i) => {
    if (done) return stage.status;
    if (!checking) return 'waiting';
    if (!secondPass) {
      // The first draft: the flagging stage runs, finds the problem, and the rest never start.
      if (!plan.caught || i !== FLAGGING_STAGE) return 'waiting';
      if (t < plan.caught.start) return 'running';
      return t < plan.caught.end ? 'flagged' : 'waiting';
    }
    const span = plan.stages[i];
    if (t < span.start) return 'waiting';
    return t < span.end ? 'running' : stage.status;
  });

  const phase: ReplayPhase = done ? 'done' : checking ? 'checking' : sent ? 'writing' : 'typing';
  return {
    phase,
    step: done ? 3 : checking ? 2 : sent ? 1 : 0,
    typed,
    sent,
    filesListed,
    filesDone,
    writing,
    stages,
    caught,
    retried,
    progress: clamp((t - plan.typeStart) / (plan.doneAt - plan.typeStart), 0, 1),
  };
}

/** The delivered result: what the prerendered page, a visitor who prefers
 * reduced motion and a finished replay all show. */
export function finalFrame(demo: HomeDemo, plan: ReplayPlan): ReplayFrame {
  return frameAt(demo, plan, plan.doneAt);
}

/** The lines of the first draft's excerpt that the finding itself names
 * ("server.lua line 51 … on line 47"): the ones the page marks. */
export function flaggedLines(demo: HomeDemo): number[] {
  const named = new Set((demo.firstDraft.finding.match(/\bline (\d+)/g) ?? []).map((m) => Number(m.slice(5))));
  const { from, lines } = demo.firstDraft.before;
  return lines.map((_, i) => from + i).filter((n) => named.has(n));
}

/** The lines of the delivered excerpt that the first draft's excerpt did not
 * have: what the correction wrote. */
export function fixedLines(demo: HomeDemo): number[] {
  const before = new Set(demo.firstDraft.before.lines);
  const { from, lines } = demo.firstDraft.after;
  return lines.map((line, i) => (line.trim() !== '' && !before.has(line) ? from + i : 0)).filter((n) => n > 0);
}

/** The finding as the page shows it: the validator's sentence up to the point
 * where it starts telling the model how to rewrite the code. */
export function findingSummary(finding: string): string {
  const cut = finding.indexOf(' — ');
  const head = cut > 0 ? finding.slice(0, cut) : finding;
  const racing = /otherwise ([^.]+)\./.exec(finding);
  return racing ? `${head}; ${racing[1]}.` : `${head}.`;
}
