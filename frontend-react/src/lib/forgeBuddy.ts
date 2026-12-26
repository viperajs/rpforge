import type { BuddyOutcome, BuddyRun, BuddyRunKind } from './buddyBus.ts';
import type { Mood } from './buddySprite.ts';
import { SOCIAL_PROFILES } from './socials.ts';

// Forge, the helper in the corner (components/buddy/ForgeBuddy.tsx): what it
// is doing, what it says and where it stands. Its tips are fixed text — no
// model call, no cost — and say only what the product does. Pure, so node's
// test runner covers it (tests/forgeBuddy.test.mjs).

/** A speech bubble. `install`: it offers the install steps. */
export interface Bubble {
  kind: 'greet' | 'nudge' | 'stage' | 'done' | 'error';
  text: string;
  sub?: string;
  install?: boolean;
}

export const GREETING = "Hi, I'm Forge. Click me for tips on getting a good script.";

export const NUDGE: Bubble = {
  kind: 'nudge',
  text: 'Add a little more detail: what the script does, who uses it, the framework and the UI.',
  sub: 'Two or three sentences get a better result than a few words.',
};

/** How long a bubble stays up on its own (ms); the visitor can close it sooner. */
export const SAY_MS: Record<Exclude<Bubble['kind'], 'stage'>, number> = {
  greet: 15_000, nudge: 12_000, done: 12_000, error: 14_000,
};

/** How long a stage bubble stays up after the stage starts (ms). The chat's
 * own row says the same thing for as long as the run lasts; hovering Forge
 * shows it again. */
export const STAGE_MS = 8000;

const NOUN: Record<BuddyRunKind, string> = { plan: 'plan', build: 'build', convert: 'conversion', fix: 'fix' };

/** The run's stage, from what the server reported: file_start events while
 * the code is written, then the commit point, after which the checks run
 * (verify_pipeline: the Lua compile, the security scan, the manifest). */
export function stageBubble(run: BuddyRun): Bubble {
  if (run.kind === 'plan') return { kind: 'stage', text: 'Writing your plan…', sub: 'Plans are free.' };
  if (run.written) {
    const what = run.kind === 'fix' ? 'the fix' : run.kind === 'convert' ? 'the conversion' : 'your script';
    return {
      kind: 'stage',
      text: `Checking ${what}: Lua compile, security scan, manifest.`,
      sub: 'If a check fails, it is corrected once.',
    };
  }
  const doing = run.kind === 'fix' ? 'Writing the fix' : run.kind === 'convert' ? 'Converting' : 'Writing your script';
  return {
    kind: 'stage',
    text: run.file ? `${doing}: ${run.file}` : `${doing}…`,
    sub: run.files > 1 ? `${run.files} files so far.` : undefined,
  };
}

const back = (credits: number | null) =>
  credits === null ? 'nothing was charged.' : `your credit${credits === 1 ? ' is' : 's are'} back.`;

/** What Forge says when a run ends (buddyBus.outcomeOf). A failed paid run's
 * hold was given back before its error event was sent; a plan costs nothing. */
export function outcomeBubble(o: BuddyOutcome): Bubble {
  if (o.result === 'questions') {
    return { kind: 'done', text: 'Answer a few questions first. The plan is written from your answers.' };
  }
  if (o.result === 'done') {
    if (o.kind === 'plan') return { kind: 'done', text: 'Your plan is ready. Edit what is missing, then Generate.' };
    if (o.kind === 'fix') return { kind: 'done', text: 'Your fix is ready. Every change is shown under it.' };
    const what = o.kind === 'convert' ? 'conversion' : 'script';
    if (o.ownSteps) return { kind: 'done', text: `Your ${what} is ready — its README has the install steps.` };
    return { kind: 'done', text: `Your ${what} is ready — read the install steps.`, install: true };
  }
  if (o.result === 'stopped') return { kind: 'error', text: 'Cancelled. Nothing was charged.' };
  if (o.kind === 'plan') return { kind: 'error', text: 'That plan failed. Plans are free — try again.' };
  return { kind: 'error', text: `That ${NOUN[o.kind]} failed — it's free, ${back(o.credits)}` };
}

export interface BuddyState {
  /** The chat's run on screen, while it streams. */
  run: BuddyRun | null;
  /** The stage whose bubble went quiet (stageKey). */
  quietStage: string | null;
  /** The greeting, the nudge, or how the last run ended. */
  say: Bubble | null;
  hovering: boolean;
  panel: 'closed' | 'tips' | 'install';
  tip: number;
}

export const INITIAL: BuddyState = { run: null, quietStage: null, say: null, hovering: false, panel: 'closed', tip: 0 };

export type BuddyEvent =
  | { type: 'run'; run: BuddyRun | null }
  | { type: 'outcome'; outcome: BuddyOutcome }
  | { type: 'greet' }
  | { type: 'nudge' }
  | { type: 'quiet' }
  | { type: 'stageQuiet' }
  | { type: 'hover'; on: boolean }
  | { type: 'toggle' }
  | { type: 'close' }
  | { type: 'next'; count: number }
  | { type: 'install' }
  | { type: 'tips' };

/** A stage: the run's kind and which side of the commit point it is on. */
export const stageKey = (run: BuddyRun): string => `${run.kind}:${run.written ? 'checking' : 'writing'}`;

export function buddyReducer(s: BuddyState, e: BuddyEvent): BuddyState {
  switch (e.type) {
    case 'run':
      // A new run clears what was said before it; a run that ends without an
      // outcome (refused before its stream, or a stream that broke off) just
      // ends — the chat says what happened.
      if (!e.run) return s.run ? { ...s, run: null, quietStage: null } : s;
      return { ...s, run: e.run, say: s.run ? s.say : null, quietStage: s.run ? s.quietStage : null };
    case 'outcome':
      return { ...s, run: null, quietStage: null, say: outcomeBubble(e.outcome) };
    case 'greet':
      return s.run || s.panel !== 'closed' ? s : { ...s, say: { kind: 'greet', text: GREETING } };
    case 'nudge':
      return s.run || s.panel !== 'closed' ? s : { ...s, say: NUDGE };
    case 'quiet':
      return s.say ? { ...s, say: null } : s;
    case 'stageQuiet':
      return s.run ? { ...s, quietStage: stageKey(s.run) } : s;
    case 'hover':
      return s.hovering === e.on ? s : { ...s, hovering: e.on };
    case 'toggle':
      return s.panel === 'closed' ? { ...s, panel: 'tips', tip: 0, say: null } : { ...s, panel: 'closed' };
    case 'close':
      return s.panel === 'closed' ? s : { ...s, panel: 'closed' };
    case 'next':
      return { ...s, panel: 'tips', tip: e.count > 0 ? (s.tip + 1) % e.count : 0 };
    case 'install':
      return { ...s, panel: 'install', say: null };
    case 'tips':
      return { ...s, panel: 'tips' };
  }
}

/** Which sprite is on: working while a run streams, then done or error with
 * its outcome, talking while a bubble is up, waving under the pointer. */
export function moodOf(s: BuddyState): Mood {
  if (s.run) return 'working';
  if (s.say?.kind === 'done') return 'done';
  if (s.say?.kind === 'error') return 'error';
  if (s.say) return 'talking';
  if (s.hovering) return 'hover';
  return 'idle';
}

/** The bubble on screen, if any: never with the panel open; a run's stage
 * until it goes quiet, and again under the pointer. */
export function bubbleOf(s: BuddyState): Bubble | null {
  if (s.panel !== 'closed') return null;
  if (s.run) return stageKey(s.run) !== s.quietStage || s.hovering ? stageBubble(s.run) : null;
  return s.say;
}

// ── Tips ─────────────────────────────────────────────────────────────────────

export interface TipLink { label: string; to: string; external?: boolean }
export interface Tip { text: string; link?: TipLink }
export interface TipSet { title: string; tips: Tip[] }

/** The tiers a ScriptForge tip names, from GET /models/tiers. `credits`
 * is null when the price is not a plain number of credits (credits v2 charges
 * by use). */
export interface TierNames {
  standard: { label: string; credits: number | null };
  plus: { label: string; credits: number | null };
  pro: { label: string; credits: number | null };
}

export const DISCORD_URL = SOCIAL_PROFILES.find((p) => p.label === 'Discord')!.href;

const DEFAULT_TIERS: TierNames = {
  standard: { label: 'Standard', credits: null }, plus: { label: 'Pro', credits: null }, pro: { label: 'RPForge 2.0', credits: null },
};

const credits = (n: number | null) => (n === null ? '' : ` (${n} ${n === 1 ? 'credit' : 'credits'})`);

function scriptforgeTips(t: TierNames): Tip[] {
  return [
    { text: 'Describe what the script does, who uses it, the framework and the UI. Two or three sentences, not five words.' },
    { text: 'Use the Plan step — it is free. Read the plan, edit what is missing, then press Generate.' },
    {
      text: `${t.standard.label}${credits(t.standard.credits)} fits small scripts, ${t.plus.label}${credits(t.plus.credits)} most `
        + `resources with a UI. ${t.pro.label}${credits(t.pro.credits)} is for big systems with many files.`,
    },
    {
      text: 'A failed generation is never charged. A script with a bug? Post its ID (on the files card) in #bug-reports '
        + 'on our Discord.',
      link: { label: 'Open Discord', to: DISCORD_URL, external: true },
    },
  ];
}

const CONVERT_TIPS: Tip[] = [
  { text: 'Attach the whole resource as a zip, so events and calls stay matched across its files.' },
  { text: 'Pick the framework the code is written for (From) and the one you want. A conversion that fails is not charged.' },
];

const FIX_TIPS: Tip[] = [
  { text: 'Paste the error from F8 or the server console together with the file — the fix starts from that error.' },
  { text: 'Every change comes back as a diff, and everything else stays as it was. A fix that does not pass the checks is not charged.' },
];

const CHECKER_TIPS: Tip[] = [
  { text: 'Paste the whole resource, fxmanifest.lua included — or upload its zip — so the manifest can be checked against the files.' },
  { text: 'It is free and needs no account. Nothing runs your code: the checks only read it.' },
];

const TUNER_TIPS: Tip[] = [
  { text: 'A tune is a starting point. Test-drive the car and tweak the values.' },
  { text: 'Cars and bikes can be tuned. Boats, aircraft and trailers are only checked.' },
];

const GENERAL_TIPS: Tip[] = [
  { text: 'Start in ScriptForge: describe the script in two or three sentences and keep the free Plan step.', link: { label: 'Open ScriptForge', to: '/scriptforge' } },
  { text: 'Have a resource already? The Script Checker is free and runs nothing.', link: { label: 'Open the Script Checker', to: '/fivem-script-checker' } },
  { text: 'A failed generation is never charged.' },
];

/** The tips for the page the visitor is on. */
export function tipsFor(pathname: string, search: string, tiers: TierNames | null = null): TipSet {
  if (pathname === '/scriptforge') {
    const mode = new URLSearchParams(search).get('mode');
    if (mode === 'fix') return { title: 'Fixing a script', tips: FIX_TIPS };
    if (mode === 'convert') return { title: 'Converting a script', tips: CONVERT_TIPS };
    return { title: 'Getting a good script', tips: scriptforgeTips(tiers ?? DEFAULT_TIERS) };
  }
  if (pathname === '/fivem-script-checker' || pathname === '/fivem-script-checker-editor') {
    return { title: 'Script Checker', tips: CHECKER_TIPS };
  }
  if (pathname === '/fivem-handling-tuner') return { title: 'Handling Tuner', tips: TUNER_TIPS };
  return { title: 'Getting started', tips: GENERAL_TIPS };
}

/** The tiers' names and prices from GET /models/tiers; a price only when
 * it is a plain count (before credits v2, whose tiers carry `screenshot_credits`). */
export function tierNames(tiers: Record<string, { label?: unknown; credits?: unknown; screenshot_credits?: unknown }> | null): TierNames | null {
  if (!tiers?.standard || !tiers.plus || !tiers.pro) return null;
  const one = (t: { label?: unknown; credits?: unknown; screenshot_credits?: unknown }, fallback: string) => ({
    label: typeof t.label === 'string' && t.label ? t.label : fallback,
    credits: t.screenshot_credits === undefined && Number.isInteger(t.credits) && (t.credits as number) > 0
      ? t.credits as number : null,
  });
  return { standard: one(tiers.standard, 'Standard'), plus: one(tiers.plus, 'Pro'), pro: one(tiers.pro, 'RPForge 2.0') };
}

/** How to install a script (backend readme_generator.py's Installation steps). */
export const INSTALL_STEPS: string[] = [
  "Put the resource folder in your server's resources/ folder.",
  'Add ensure <name> to server.cfg — the README names it.',
  'If it came with an .sql file, import it into your database.',
  'Restart the server, or run refresh and then ensure <name>.',
];

export const DEPLOY_NOTE = 'Deploy to Server can copy the files to your server for you; you still move the folder and run ensure.';

/** Where Deploy to Server is set up: the Account page's paired servers. */
export const DEPLOY_LINK: TipLink = { label: 'Set up Deploy to Server', to: '/dashboard#servers' };

// ── Placement ────────────────────────────────────────────────────────────────

export interface Box { top: number; right: number; bottom: number; left: number }

/** Where Forge stands (CSS right/bottom, px). In the corner, except in the
 * chat, where the input bar and its Build button sit at the bottom: there it
 * stands just above the input bar, at the right edge of the chat column —
 * never over the result panel beside it. */
export function placement(view: { width: number; height: number }, dock: { composer: Box; column: Box } | null):
  { right: number; bottom: number; docked: boolean } {
  if (!dock) return { right: 16, bottom: 16, docked: false };
  return {
    right: Math.max(8, Math.round(view.width - dock.column.right + 12)),
    bottom: Math.max(16, Math.round(view.height - dock.composer.top + 8)),
    docked: true,
  };
}
