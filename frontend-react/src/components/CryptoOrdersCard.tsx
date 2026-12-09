import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import Icon from './Icon';
import { PAY_CRYPTO_PATH, ordersSummary } from '../lib/cryptoPay';
import { cryptoOrdersSummary } from '../lib/cryptoPayApi';

/** Account page: the way back to an account's crypto orders (/pay-crypto),
 * shown only to an account that has any — counts from the server, never an
 * order, so never the address. */
export default function CryptoOrdersCard() {
  const [line, setLine] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    cryptoOrdersSummary().then((counts) => { if (live) setLine(ordersSummary(counts)); }).catch(() => { /* no card */ });
    return () => { live = false; };
  }, []);

  if (!line) return null;
  return (
    <section id="crypto" className="card mt-4 scroll-mt-24 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <div className="field-label">Crypto payments</div>
        <p className="mt-1 text-sm text-subtle">Your USDC orders and where each one stands. {line}</p>
      </div>
      <Link to={PAY_CRYPTO_PATH} className="btn-outline self-start sm:self-center">Open your orders <Icon name="arrowRight" /></Link>
    </section>
  );
}
