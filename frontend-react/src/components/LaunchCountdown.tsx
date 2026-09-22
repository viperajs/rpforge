import { useEffect, useState } from 'react';
import type { PromoStatus } from '../lib/catalog';

// Display only: the server decides which price checkout charges. The deadline
// comes from the API (one fixed date for everyone); nothing is stored locally.
// `server_now` corrects for a visitor whose device clock is off.
export default function LaunchCountdown({ promo, onExpire }: { promo: PromoStatus; onExpire: () => void }) {
  const endsAt = Date.parse(promo.ends_at);
  const [skew] = useState(() => Date.parse(promo.server_now) - Date.now());
  const [remaining, setRemaining] = useState(() => endsAt - (Date.now() + skew));

  useEffect(() => {
    const tick = () => {
      const left = endsAt - (Date.now() + skew);
      setRemaining(left);
      if (left <= 0) {
        clearInterval(id);
        onExpire();
      }
    };
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [endsAt, skew, onExpire]);

  if (remaining <= 0) return null;
  const total = Math.floor(remaining / 1000);
  const units = [
    ['days', Math.floor(total / 86400)],
    ['hours', Math.floor(total / 3600) % 24],
    ['minutes', Math.floor(total / 60) % 60],
    ['seconds', total % 60],
  ] as const;

  return (
    <div role="timer" aria-label="Launch pricing ends in" className="mb-10 text-center">
      <div className="text-amber-400 text-xs font-bold uppercase tracking-widest mb-3 font-display">
        Launch pricing ends in
      </div>
      <div className="inline-flex gap-2 sm:gap-3">
        {units.map(([label, value]) => (
          <div key={label} className="bg-[#0d0d13] border border-amber-500/20 rounded-xl w-16 sm:w-20 py-2.5">
            <div className="text-2xl sm:text-3xl font-black text-white tabular-nums">
              {String(value).padStart(2, '0')}
            </div>
            <div className="text-[10px] sm:text-xs text-gray-500 uppercase tracking-wide">{label}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
