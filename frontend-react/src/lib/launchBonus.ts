/** The first-purchase bonus on /pricing. It runs on its own, not with the
 * launch prices: backend main._maybe_launch_bonus gives it to the first
 * LAUNCH_BONUS_LIMIT distinct buyers whenever they buy, and GET
 * /credits/launch-bonus says whether any slot is left. The FAQ mentions it
 * only while one is — in the prerendered HTML from the build's own read of
 * that endpoint (buildLaunchBonus.ts), in the browser from a fresh one. */

/** Whether the bonus still has slots. Anything but an explicit
 * `active: true` reads as gone: the page never promises a bonus it could
 * not confirm. */
export function bonusOpen(data: unknown): boolean {
  return typeof data === 'object' && data !== null && (data as { active?: unknown }).active === true;
}

/** The "Is there a free trial?" answer: the free credit, plus the bonus
 * sentence while slots remain. */
export function trialAnswer(t: (key: string) => string, open: boolean): string {
  const base = t('pricing.faq.trial.a');
  return open ? `${base} ${t('pricing.faq.trial.bonus')}` : base;
}
