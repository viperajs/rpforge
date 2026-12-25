import Icon from './Icon';
import { Link } from 'react-router';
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
      className={`usage-badge ${
        compact ? 'px-3 min-h-[36px]' : 'px-4 min-h-[40px]'
      } ${empty ? 'is-empty' : ''}`}
    >
      <span className={empty ? 'text-bad' : 'text-pick'}><Icon name="credits" /></span>
      <span className="font-bold tabular-nums text-ink">{credits}</span>
      <span className="text-muted hidden xs:inline">{credits === 1 ? 'credit' : 'credits'}</span>
      {trial && (
        <span className="text-pick border-l border-line-strong pl-2 ml-0.5 whitespace-nowrap">
          <span className="hidden sm:inline">{trialLabel}</span>
          <span className="sm:hidden">{t('credits.trialShort').replace('{n}', String(trial.credits))}</span>
        </span>
      )}
      {empty && <span className="text-bad font-medium ml-0.5 hidden sm:inline">Top up</span>}
    </Link>
  );
}
