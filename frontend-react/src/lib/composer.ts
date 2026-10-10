/** The chat composer's layout decisions per mode, pure so node --test loads
 * them (components/chat/Composer.tsx renders them). On a phone the thread has
 * to keep the screen: reading a fix's diff through what the composer leaves
 * is the point of Fix mode. */

export type ComposerMode = 'build' | 'convert' | 'fix';

/** Whether entering a mode opens the controls even where they fold away
 * (below md, behind the summary row). Only Convert's: its From has no
 * default. Fix's one control, the model, has one, so it folds like Generate's
 * — Fix opened them on every entry and after every reload until 2026-10-10. */
export function opensControls(mode: ComposerMode): boolean {
  return mode === 'convert';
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
