import Icon from './Icon';
import {
  CRYPTO_CONTINUE, METHOD_LABELS, PAY_CRYPTO_PATH, PAY_METHODS, PAY_WITH_LABEL, cryptoButtonLabel, cryptoTotalText,
} from '../lib/cryptoPay';
import type { PayWith } from '../lib/usePayMethod';

/** "Pay with: Card / Crypto (USDC)" in the pricing pages' review box: two
 * radios drawn as one segmented control in the buttons' shape (index.css
 * .pay-seg). Nothing is rendered while the server takes no crypto payments,
 * so the box is then the one it always was. What can be picked and the hint
 * under it are lib/cryptoPay.ts cryptoChoice's. */
export function PayWithSelector({ pay, disabled = false }: { pay: PayWith; disabled?: boolean }) {
  if (!pay.choice.shown) return null;
  return (
    <fieldset className="mb-5" data-pay-with>
      <legend className="field-label">{PAY_WITH_LABEL}</legend>
      <div className="pay-seg">
        {PAY_METHODS.map((method) => {
          const off = disabled || (method === 'crypto' && pay.choice.disabled);
          const on = pay.method === method;
          return (
            <label key={method} className="pay-opt">
              <input type="radio" name="pay-method" value={method} className="pay-input" checked={on} disabled={off}
                aria-describedby={method === 'crypto' && pay.choice.hint ? 'pay-with-hint' : undefined}
                onChange={() => pay.pick(method)} />
              <span className="pay-box">{on && <Icon name="check" />}{METHOD_LABELS[method]}</span>
            </label>
          );
        })}
      </div>
      {pay.choice.hint && <p id="pay-with-hint" className="mt-2 text-sm text-subtle">{pay.choice.hint}</p>}
    </fieldset>
  );
}

/** The Total line while Crypto is picked: what the pack comes to in USDC —
 * the range an order lands in, then the order's own amount — and the card
 * price it was made from under it. */
export function CryptoTotal({ pay, approx }: { pay: PayWith; approx: string }) {
  if (!pay.pack) return null;
  return (
    <>
      <p className="text-lg font-semibold text-accent" data-crypto-total>
        Total: {cryptoTotalText(pay.pack, pay.network, pay.made)} · One-time payment
      </p>
      <p className="text-sm text-subtle">
        ≈ {approx}{pay.made ? '' : ' · Your order sets the exact amount, to the cent.'}
      </p>
    </>
  );
}

/** The main button while Crypto is picked. Before the order: "Continue with
 * crypto →" (it submits the form, so the Terms box is required as for a
 * card). After it: the order's amount and a link to it — the new tab was
 * opened already, and a browser that blocked it says nothing. */
export function CryptoSubmit({ pay, accepted, busy, signedIn }: {
  pay: PayWith; accepted: boolean; busy: boolean; signedIn: boolean;
}) {
  if (pay.made) {
    return (
      <div className="mt-5" data-crypto-made>
        <p className="notice notice-accent text-sm" role="status">
          <Icon name="check" />
          <span>
            Your order is ready: send exactly <strong className="tabular-nums">{pay.made.usdc_amount} USDC</strong> on {pay.network} within {pay.orderMinutes} minutes.
            The address is on the order, which opened in a new tab.
          </span>
        </p>
        <a href={PAY_CRYPTO_PATH} target="_blank" rel="noopener noreferrer" className="btn-primary btn-block btn-lg mt-4">
          Open your crypto order <Icon name="arrowRight" />
        </a>
      </div>
    );
  }
  const label = cryptoButtonLabel({ busy, signedIn });
  return (
    <>
      <button type="submit" disabled={!accepted || busy || !pay.pack} className="btn-primary btn-block btn-lg mt-5">
        {label}{label === CRYPTO_CONTINUE && <> <Icon name="arrowRight" /></>}
      </button>
      {pay.problem && (
        <p role="alert" className="mt-3 text-sm text-red-400">
          {pay.problem.message}{' '}
          {pay.problem.code === 'too_many_open' && (
            <a href={PAY_CRYPTO_PATH} target="_blank" rel="noopener noreferrer" className="link">See your orders</a>
          )}
        </p>
      )}
    </>
  );
}
