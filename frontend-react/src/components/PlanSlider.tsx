import { formatPrice, generationsText, planOption, type SubscriptionPlan, type TierCosts } from '../lib/catalog';

/** Credits a month on a slider, with the server's price for that size (the
 * catalog's options — nothing is computed here) and what it buys. Used by
 * Pricing and by the Account page's "Change size". */
export default function PlanSlider({ id, plan, tiers, value, onChange, disabled = false }: {
  id: string;
  plan: SubscriptionPlan;
  tiers: TierCosts;
  value: number;
  onChange: (credits: number) => void;
  disabled?: boolean;
}) {
  const option = planOption(plan, value);
  const price = formatPrice(option.amount_cents, plan.currency);
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="field-label !mb-0">Credits a month</label>
        <span className="font-display text-2xl font-bold tabular-nums">{option.credits}</span>
      </div>
      <input
        id={id}
        type="range"
        min={plan.min_credits}
        max={plan.max_credits}
        step={plan.step}
        value={option.credits}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))}
        aria-valuetext={`${option.credits} credits a month, ${price} a month`}
        className="mt-3 w-full min-h-[32px] accent-amber-500 cursor-pointer disabled:cursor-default"
      />
      <div className="flex justify-between text-xs text-subtle tabular-nums" aria-hidden="true">
        <span>{plan.min_credits}</span><span>{plan.max_credits}</span>
      </div>
      <div className="mt-4 flex flex-wrap items-end gap-x-2">
        <span className="font-display text-4xl font-bold tabular-nums tracking-tight">{price}</span>
        <span className="pb-1.5 text-sm text-subtle">a month</span>
      </div>
      <p className="mt-1 text-sm text-muted">
        {formatPrice(option.cents_per_credit, plan.currency)} per credit · {generationsText(option.credits, tiers)}
      </p>
    </div>
  );
}
