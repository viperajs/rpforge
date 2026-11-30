/** The chat composer's layout decisions per mode, pure so node --test loads
 * them (components/chat/Composer.tsx renders them). On a phone the thread has
 * to keep the screen: reading a fix's diff through what the composer leaves
 * is the point of Fix mode. */

export type ComposerMode = 'build' | 'convert' | 'fix';

/** What entering a mode (or its balance changing) does to the controls where
 * they fold away (below md, behind the summary row): true opens them, false
 * folds them, null leaves them as they are. Only Convert opens them: its From
 * has no default. Fix's one control, the model, has one, so it folds like
 * Generate's — Fix opened them on every entry and after every reload until
 * 2026-10-10. A Convert the balance blocks folds them: with the out-of-credits
 * note above the composer, its open controls left a 667 px phone no thread
 * (the balance arrives after the first render, so this answers that change). */
export function controlsOnEntry(mode: ComposerMode, blocked = false): boolean | null {
  return mode === 'convert' ? !blocked : null;
}

/** Fix mode's inputs: the console-error box is two rows (its placeholder on a
 * phone) until a resource or an error is in, and the introduction under the
 * bar is shown until the thread has a fix — not again under every one, when
 * the composer has emptied itself for the next. */
export function fixInputs(s: { attached: boolean; pasting: boolean; errorText: string; threadHasFix: boolean }):
  { errorRows: number; intro: boolean } {
  return {
    errorRows: s.attached || s.pasting || s.errorText ? 4 : 2,
    intro: !s.attached && !s.pasting && !s.threadHasFix,
  };
}

/** What the folded controls are set to, as the phone's summary button says it
 * (below md the model and the Plan switch — or Convert's From → To — fold
 * behind it). It sits beside the send button, which names the price, under
 * the framework chips and the mode toggle, so it repeats none of the three:
 * with all of them in it ("Fix · QBCore · Standard · 1 credit") it does not
 * fit beside that button on a phone. */
export function controlsSummary(s: {
  mode: ComposerMode;
  /** Convert's source framework; null until the user picks one. */
  from: string | null;
  framework: string;
  /** The picked model's label (Fix: the fix's own model). */
  tierLabel: string;
  planOn: boolean;
}): string {
  if (s.mode === 'convert') return `${s.from ?? 'From ?'} → ${s.framework}`;
  if (s.mode === 'fix') return s.tierLabel;
  return `${s.tierLabel} · Plan ${s.planOn ? 'on' : 'off'}`;
}
