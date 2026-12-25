/** What each model is best at, for Pricing and the composer's model buttons.
 * Copy only: the labels and credit prices still come from the server
 * (GET /credits/packs `tiers`, GET /models/tiers). Kept to what the pipeline
 * itself shows: Standard has the smallest output budget and passed the easy
 * benchmark task but ran out of room on the medium and hard ones
 * (benchmarks/results/2026-10-03-after-fixes); Pro is told to think longer
 * than Standard and is the tier whole-resource conversions run on; RPForge 2.0
 * has the largest budget and passed all three.
 * Pure — tests/tierStrengths.test.mjs loads it straight in node. */

export interface TierStrength {
  bestFor: string;
  examples: string;
}

export const TIER_STRENGTHS: Record<'standard' | 'plus' | 'pro', TierStrength> = {
  standard: {
    bestFor: 'Smaller scripts with one job to do',
    examples: 'A command, a shop, a simple job or HUD element, converting a single file.',
  },
  plus: {
    bestFor: 'Multi-file resources with a UI',
    examples: 'NUI menus and tablets, heists and jobs split over several files, converting a whole resource. Thinks longer than Standard before it writes.',
  },
  pro: {
    bestFor: 'Big systems that need planning',
    examples: 'Jobs with several locations and steps, inventories, MDT and dispatch, economies with a database. Has by far the most room to plan and write.',
  },
};

/** The composer's tooltip: "Pro · 2 credits per message — best for multi-file resources with a UI". */
export function tierTitle(key: string, label: string, creditsLabel: string): string {
  const s = (TIER_STRENGTHS as Record<string, TierStrength | undefined>)[key];
  return s
    ? `${label} · ${creditsLabel} per message — best for ${s.bestFor[0].toLowerCase()}${s.bestFor.slice(1)}`
    : `${label} · ${creditsLabel} per message`;
}
