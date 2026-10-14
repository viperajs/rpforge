/** What the "Not enough credits" dialog (UpgradeModal) is told when a charge
 * is refused for the balance. A hold comes whole from one bucket
 * (main._reserve_credits): trial credits pay only on a tier that takes them,
 * and pay all of it or none, so 1 paid + 1 trial can't pay a 2-credit fix. The
 * dialog counts both, as the navbar does, and says why they don't add up —
 * "you have 1 left" beside a navbar showing a trial credit too said neither.
 * Pure, so tests/shortfall.test.mjs can run it. */
export interface Shortfall {
  required: number;
  /** Paid credits. */
  balance: number;
  /** Trial credits, when this tier takes them (else 0). */
  trial: number;
  /** The user has trial credits, but this tier can't take them. */
  trialOnly: boolean;
  /** Both buckets hold credits and neither pays alone: a charge is never split. */
  oneBucket: boolean;
}

export function shortfallFor(required: number, paid: number | null, trialCredits: number, trialOk: boolean): Shortfall {
  const balance = paid ?? 0;
  const trial = trialOk ? trialCredits : 0;
  return { required, balance, trial, trialOnly: !trialOk && trialCredits > 0, oneBucket: balance > 0 && trial > 0 };
}
