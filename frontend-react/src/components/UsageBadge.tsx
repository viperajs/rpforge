import Icon from './Icon';
import { Link } from 'react-router-dom';
import { trialText, useCredits } from '../lib/credits';
import { formatShortDate } from '../lib/format';
import { useT } from '../lib/i18n';

/** Credit balance pill — links to the pricing page to top up. The number is
 *  pack plus monthly-plan credits (both pay for any tier; the title says how
 *  many are the plan's and when they expire). Trial credits (Standard-only,
 *  expiring) are shown next to it, never added to it. */
export default function UsageBadge({ compact = false }: { compact?: boolean }) {
  const { credits, subscription, trial } = useCredits();
  const t = useT();

  if (credits === null) return null;

  const empty = credits === 0 && !trial;
  const trialLabel = trial ? trialText(t, trial) : '';

  return (
    <Link
      to="/pricing"
      title={empty
        ? 'You have no credits left. Buy a pack on Pricing.'
        : `Your credit balance${subscription ? ` · ${subscription.credits} of them from your monthly plan, expiring ${formatShortDate(subscription.expiresAt)}` : ''}${trial ? ` · ${trialLabel} · ${t('credits.trialStandardOnly')}` : ''}`}
      className={`usage-badge gap-1.5 rounded-full border text-sm transition-colors ${
        compact ? 'px-3 min-h-[36px]' : 'px-4 min-h-[40px]'
      } ${
        empty
          ? 'bg-red-500/10 border-red-500/30 hover:border-red-500/50'
          : 'bg-surface-2 border-line-strong hover:border-accent/50'
      }`}
    >
      <span className={empty ? 'text-red-400' : 'text-accent'}><Icon name="credits" /></span>
      <span className="font-semibold tabular-nums text-ink">{credits}</span>
      <span className="text-muted hidden xs:inline">{credits === 1 ? 'credit' : 'credits'}</span>
      {trial && (
        <span className="text-sky-400 border-l border-line-strong pl-2 ml-0.5 whitespace-nowrap">
          <span className="hidden sm:inline">{trialLabel}</span>
          <span className="sm:hidden">{t('credits.trialShort').replace('{n}', String(trial.credits))}</span>
        </span>
      )}
      {empty && <span className="text-red-400 font-medium ml-0.5 hidden sm:inline">Top up</span>}
    </Link>
  );
}
