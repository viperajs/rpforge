import Icon from './Icon';
import { Link } from 'react-router-dom';
import { trialText, useCredits } from '../lib/credits';
import { useT } from '../lib/i18n';

/** Credit balance badge — links to the pricing page to top up. Trial credits
 *  (Standard-only, expiring) are shown next to the paid balance, never added to it. */
export default function UsageBadge({ compact = false }: { compact?: boolean }) {
  const { credits, trial } = useCredits();
  const t = useT();

  if (credits === null) return null;

  const empty = credits === 0 && !trial;
  const trialLabel = trial ? trialText(t, trial) : '';

  return (
    <Link
      to="/pricing"
      title={empty
        ? 'You’re out of credits — buy a pack'
        : `${trial ? `${trialLabel} · ${t('credits.trialStandardOnly')} · ` : ''}ScriptForge: Standard 1 credit · Advanced 4 credits · RPForge 2.0 8 credits per generation`}
      className={`usage-badge gap-1.5 rounded-xl border text-sm transition-colors ${
        compact ? 'px-3 py-1.5' : 'px-4 py-2'
      } ${
        empty
          ? 'bg-red-500/10 border-red-500/30 hover:border-red-500/50'
          : 'bg-[#111] border-white/[0.07] hover:border-amber-500/40'
      }`}
    >
      <span className={empty ? 'text-red-400' : 'text-amber-400'}><Icon name="credits" /></span>
      <span className={`font-bold ${empty ? 'text-red-400' : 'text-amber-400'}`}>{credits}</span>
      <span className="text-gray-400">{credits === 1 ? t('common.credit') : t('common.credits')}</span>
      {trial && (
        <span className="text-sky-400 border-l border-white/[0.1] pl-2 ml-0.5 whitespace-nowrap">
          <span className="hidden sm:inline">{trialLabel}</span>
          <span className="sm:hidden">{t('credits.trialShort').replace('{n}', String(trial.credits))}</span>
        </span>
      )}
      {empty && <span className="text-red-400 font-semibold ml-1">{t('common.topUp')}</span>}
    </Link>
  );
}
