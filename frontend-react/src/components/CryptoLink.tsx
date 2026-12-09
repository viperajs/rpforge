import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { PAY_CRYPTO_PATH, PRICING_LINE } from '../lib/cryptoPay';
import { cryptoStatus } from '../lib/cryptoPayApi';

/** The small line under the packs on /pricing: "Prefer crypto? Pay with USDC
 * on Base →". Only while the server says it takes crypto payments
 * (GET /crypto/status): a server without a receiving address shows no link to
 * a page that could only say it is unavailable. Never in the prerendered
 * HTML, which is built without asking. */
export default function CryptoLink({ className = '' }: { className?: string }) {
  const [on, setOn] = useState(false);

  useEffect(() => {
    let live = true;
    cryptoStatus().then((s) => { if (live) setOn(s?.enabled === true); }).catch(() => { /* no line */ });
    return () => { live = false; };
  }, []);

  if (!on) return null;
  return (
    <p className={`text-center text-xs text-subtle ${className}`} data-crypto-link>
      {PRICING_LINE.lead}{' '}
      <Link to={PAY_CRYPTO_PATH} className="link">{PRICING_LINE.link} <span aria-hidden="true">→</span></Link>
    </p>
  );
}
