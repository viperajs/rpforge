import { Link } from 'react-router-dom';
import { useCredits } from '../lib/credits';

/** Credit balance badge — links to the pricing page to top up. */
export default function UsageBadge({ compact = false }: { compact?: boolean }) {
  const { credits } = useCredits();

  if (credits === null) return null;

  const empty = credits === 0;

  return (
    <Link
      to="/pricing"
      title={empty ? 'You’re out of credits — buy a pack' : '1 credit = 1 generation'}
      className={`inline-flex items-center gap-1.5 rounded-xl border text-sm transition-colors ${
        compact ? 'px-3 py-1.5' : 'px-4 py-2'
      } ${
        empty
          ? 'bg-red-500/10 border-red-500/30 hover:border-red-500/50'
          : 'bg-[#111] border-white/[0.07] hover:border-amber-500/40'
      }`}
    >
      <span className={empty ? 'text-red-400' : 'text-amber-400'}>⚡</span>
      <span className={`font-bold ${empty ? 'text-red-400' : 'text-amber-400'}`}>{credits}</span>
      <span className="text-gray-400">{credits === 1 ? 'credit' : 'credits'}</span>
      {empty && <span className="text-red-400 font-semibold ml-1">Top up →</span>}
    </Link>
  );
}
