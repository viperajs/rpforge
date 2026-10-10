/** What an empty chat offers under its heading (pages/ScriptForge.tsx), by the
 * composer's mode. The build ideas are Generate's — a chip switches to Generate
 * and fills in the idea — and a card offers only another mode. Until 2026-10-10
 * every mode showed both: under "What's broken?" a chip quietly left Fix, and
 * "Fix a broken script" pointed at the mode already open.
 * Pure, so tests/emptyState.test.mjs can run it. */
export type EmptyMode = 'build' | 'convert' | 'fix';

export const EXAMPLES: readonly string[] = [
  'Drug lab with 3 stations and police alerts',
  'Mechanic job with an NUI repair menu',
  'Bank heist with a hacking minigame',
  'Player-owned shops with stock management',
  'Speedometer and fuel HUD',
  '/report command that pings online admins',
];

export function emptyState(mode: EmptyMode): { examples: readonly string[]; cards: EmptyMode[] } {
  return {
    examples: mode === 'build' ? EXAMPLES : [],
    cards: (['convert', 'fix'] as const).filter((m) => m !== mode),
  };
}
